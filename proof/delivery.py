from proof.layout import IssuedLayout, LayoutDefinition


def encode_issued_layout(layout: IssuedLayout):
    return {
        'issue_id': layout.issue_id,
        **layout.definition.document(),
        'witness': list(layout.witness),
    }


def decode_issued_layout(document):
    return IssuedLayout(
        document['issue_id'], LayoutDefinition.from_document(document), tuple(document['witness']),
    )
