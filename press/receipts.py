from dataclasses import dataclass

from press.impressions import Impression


@dataclass(frozen=True)
class PressReceipt:
    impression: Impression

    def document(self):
        return self.impression.document()


def build_receipt(impression: Impression):
    return PressReceipt(impression)
