# Contributing

Kush Rishi maintains Capsule Review and decides which changes are merged. Issues normally get a first answer within a week. Only the latest `main` is supported until the first release.

## Report a problem

Use the issue forms. Never attach examination images, videos, labels, reports or anything that could identify a patient, even if you think it is anonymous. Describe the data instead (device, number of examinations, where it came from) and include the command, the version or commit, your Python version and operating system, what happened and what you expected.

## Run the tests

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
```

Browser and desktop checks, and the options they need, are listed at the end of the [user guide](docs/USER_GUIDE.md). The [Tests](.github/workflows/tests.yml) workflow is the exact definition.

## Changes

A change needs a reason: a verified defect, a usability problem a user met, or a question fixed in advance. Frozen study plans and their amendments in `research/docs/` are records and are not edited; a correction goes in a new dated amendment. Private images, scores and weights stay outside this repository, and the public source privacy check must pass.
