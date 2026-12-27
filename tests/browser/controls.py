"""Open the viewer's folded sections and menu the way a person does."""


def open_sections(page):
    """Open every closed section of the review panel."""
    closed = page.locator('.review-panel .fold:not([open])')
    while closed.count():
        closed.first.locator('> summary').click()


def choose_more(page, name):
    """Pick one action from the "More" menu beside Export review."""
    page.locator('.more > summary').click()
    page.get_by_role('button', name=name, exact=True).click()
