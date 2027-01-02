RECEIPT = """Hello {name},

you took **{title}** home. Please bring it back by {due}.
"""


def as_page(text):
    import markdown

    return markdown.markdown(text)
