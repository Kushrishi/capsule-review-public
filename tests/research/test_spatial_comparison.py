import copy

import pytest


@pytest.fixture
def generated_training_batch():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")

    class TinyModel(torch.nn.Module):
        def __init__(self, detector):
            super().__init__()
            self.detector = detector
            if detector:
                self.backbone = torch.nn.Module()
                self.backbone.body = torch.nn.Linear(1, 2)
            else:
                self.encoder = torch.nn.Linear(1, 2)
            self.fc = torch.nn.Linear(2, 2)
            self.unused = torch.nn.Parameter(torch.tensor(1.))

        def forward(self, images, targets=None):
            encoder = self.backbone.body if self.detector else self.encoder
            logits = self.fc(encoder(images[:, :1, 0, 0]))
            return {"generated_loss": logits.square().mean()} if self.detector else logits

    def make(detector):
        with torch.random.fork_rng():
            torch.manual_seed(19)
            model = TinyModel(detector)
        images = torch.full((2, 3, 576, 576), .5)
        images[1, :, 0, 0] = .75
        annotations = [{"boxes": torch.tensor([[1., 2., 3., 4.]]),
                        "labels": torch.tensor([label])} for label in (1, 2)]
        return model, images, annotations

    return make


def assert_optimizer_unchanged(torch, optimizer, before):
    after = optimizer.state_dict()
    assert after["param_groups"] == before["param_groups"]
    assert after["state"].keys() == before["state"].keys()
    for parameter, expected in before["state"].items():
        assert after["state"][parameter].keys() == expected.keys()
        for name, value in expected.items():
            assert torch.equal(after["state"][parameter][name], value)


@pytest.mark.parametrize("detector", [False, True], ids=["classifier", "detector"])
@pytest.mark.parametrize("group", ["encoder", "head"])
@pytest.mark.parametrize("fault", ["nan", "inf", "accumulation_overflow"])
def test_nonfinite_gradients_preserve_initialized_adamw(
        generated_training_batch, monkeypatch, detector, group, fault):
    torch = pytest.importorskip("torch")
    from capsule_review.spatial_comparison import make_optimizer, update

    model, images, annotations = generated_training_batch(detector)
    optimizer = make_optimizer(model, detector=detector)
    assert update(model, optimizer, images, annotations,
                  detector=detector, microbatch_size=1).isfinite()
    before_parameters = [parameter.detach().clone() for parameter in model.parameters()]
    before_optimizer = copy.deepcopy(optimizer.state_dict())
    assert len(before_optimizer["state"]) == len(before_parameters) - 1  # Unused gradients may be None.
    assert all(state["step"].item() == 1 for state in before_optimizer["state"].values())
    encoder = model.backbone.body if detector else model.encoder
    parameter = (encoder if group == "encoder" else model.fc).weight
    contributions = []

    def inject(gradient):
        assert torch.isfinite(gradient).all()
        if fault == "accumulation_overflow":
            gradient = torch.full_like(gradient, torch.finfo(gradient.dtype).max * .75)
        elif contributions:  # The first microbatch succeeds before the poisoned backward.
            gradient = torch.full_like(gradient, float(fault))
        contributions.append(gradient.detach().clone())
        return gradient

    def forbidden_step(*args, **kwargs):
        pytest.fail("Nonfinite gradients reached optimizer.step")

    handle = parameter.register_hook(inject)
    monkeypatch.setattr(optimizer, "step", forbidden_step)
    try:
        with pytest.raises(ValueError, match="Nonfinite training gradient"):
            update(model, optimizer, images, annotations, detector=detector, microbatch_size=1)
    finally:
        handle.remove()
    assert len(contributions) == 2
    if fault == "accumulation_overflow":
        assert all(torch.isfinite(value).all() for value in contributions)
        assert not torch.isfinite(contributions[0] + contributions[1]).all()
    for parameter, before in zip(model.parameters(), before_parameters):
        assert torch.equal(parameter, before)
        assert parameter.grad is None
    assert_optimizer_unchanged(torch, optimizer, before_optimizer)


@pytest.mark.parametrize("detector", [False, True], ids=["classifier", "detector"])
def test_finite_microbatch_update_matches_effective_batch(generated_training_batch, detector):
    torch = pytest.importorskip("torch")
    from capsule_review.spatial_comparison import make_optimizer, update

    model, images, annotations = generated_training_batch(detector)
    reference = copy.deepcopy(model)
    optimizer = make_optimizer(model, detector=detector)
    reference_optimizer = make_optimizer(reference, detector=detector)
    actual = update(model, optimizer, images, annotations, detector=detector, microbatch_size=1)
    expected = update(reference, reference_optimizer, images, annotations, detector=detector)
    torch.testing.assert_close(actual, expected)
    for parameter, reference_parameter in zip(model.parameters(), reference.parameters()):
        torch.testing.assert_close(parameter, reference_parameter)
        torch.testing.assert_close(parameter.grad, reference_parameter.grad)
    torch.testing.assert_close(optimizer.state_dict(), reference_optimizer.state_dict())


@pytest.mark.parametrize("detector", [False, True], ids=["classifier", "detector"])
def test_later_nonfinite_loss_clears_accumulated_gradients(generated_training_batch, detector):
    torch = pytest.importorskip("torch")
    from capsule_review.spatial_comparison import make_optimizer, update

    model, images, annotations = generated_training_batch(detector)
    optimizer = make_optimizer(model, detector=detector)
    calls = []

    def poison_second_forward(module, arguments, output):
        calls.append(None)
        if len(calls) == 2:
            assert model.fc.weight.grad is not None
            return {key: value * float("nan") for key, value in output.items()} if detector else output * float("nan")

    handle = model.register_forward_hook(poison_second_forward)
    try:
        with pytest.raises(ValueError, match="Nonfinite training loss"):
            update(model, optimizer, images, annotations, detector=detector, microbatch_size=1)
    finally:
        handle.remove()
    assert len(calls) == 2
    assert not optimizer.state
    assert all(parameter.grad is None for parameter in model.parameters())


def test_matched_encoder_update_and_inference_on_generated_images():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from torchvision.models import resnet50
    from capsule_review.spatial_comparison import build_pair, update, frame_scores, make_optimizer

    with torch.random.fork_rng():
        torch.manual_seed(19)
        control, spatial = build_pair(resnet50(weights=None).state_dict())
        for name, value in spatial.backbone.body.state_dict().items():
            assert torch.equal(value, control.state_dict()[name])
        images = torch.rand(2, 3, 576, 576)
        annotations = [{"boxes": torch.tensor([[40.,50.,90.,110.],[1.,2.,9.,12.],[200.,220.,250.,270.]]),
                        "labels": torch.tensor([1,2,2])}, {"boxes":torch.empty(0,4),"labels":torch.empty(0,dtype=torch.long)}]
        for model, detector in ((control, False), (spatial, True)):
            optimizer = make_optimizer(model, detector=detector)
            bn = spatial.backbone.body.bn1 if detector else control.bn1
            before = bn.running_mean.clone()
            assert update(model, optimizer, images, annotations, detector=detector, microbatch_size=1).isfinite()
            assert torch.equal(before, bn.running_mean)
            scores = frame_scores(model, images, detector=detector)
            assert scores.shape == (2, 2)
            assert ((scores >= 0) & (scores <= 1)).all()


def test_uncensored_scores_and_threshold_ties():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from capsule_review.spatial_comparison import proposal_maxima, development_threshold
    logits = torch.tensor([[0.,8.,-9.]]*110 + [[8.,0.,4.]])
    scores = proposal_maxima(logits,[111,0])
    assert 0 < scores[0,1] < .05
    assert scores[0,1] == logits[-1].softmax(0)[2]
    assert scores[1].tolist() == [0,0]
    assert development_threshold({"a":[.2]*39+[.8],"b":[.2]}) == .2


def test_draws_geometry_and_invalid_labels():
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    from capsule_review.spatial_comparison import matched_draws, transform_square, update
    pools = [[2,3],[4]]
    assert list(matched_draws(pools,37,16)) == list(matched_draws(pools,37,16))
    img, boxes = transform_square(torch.zeros(3,100,200),torch.tensor([[0.,0.,100.,100.]]),1,True,1,1)
    assert boxes.tolist() == [[144.,288.,432.,576.]]
    with pytest.raises(ValueError,match="foreground"):
        update(None,None,img[None],[{"boxes":boxes,"labels":torch.tensor([0])}],detector=False)
