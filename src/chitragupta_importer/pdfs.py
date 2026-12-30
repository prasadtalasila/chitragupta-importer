"""Choosing an item's main PDF, or naming why the item is left out."""

from enum import StrEnum
from hashlib import sha256
from pathlib import Path

from chitragupta_importer.model import Attachment, Item, Library

Included = dict[str, tuple[Item, Path]]


class LeftOutReason(StrEnum):
    """Why an item has no main PDF on disk and is left out of the import run."""

    NO_ATTACHMENT = "no attachment"
    NO_PDF_ATTACHMENT = "no PDF attachment"
    PDF_MISSING_ON_DISK = "PDF missing on disk"


def is_pdf(attachment: Attachment) -> bool:
    """Whether the attachment is a PDF, by content type or `.pdf` file name."""
    return attachment.content_type == "application/pdf" or (
        attachment.file_name.lower().endswith(".pdf")
    )


def main_pdf(item: Item) -> Path | LeftOutReason:
    """Return the path of the item's main PDF, or why the item is left out.

    Among PDF attachments on disk, the main PDF is the one whose file name
    has the lowest SHA-256 hash; equal names are ordered by full path.
    """
    if not item.attachments:
        return LeftOutReason.NO_ATTACHMENT
    pdfs = [attachment for attachment in item.attachments if is_pdf(attachment)]
    if not pdfs:
        return LeftOutReason.NO_PDF_ATTACHMENT
    on_disk = [
        (sha256(pdf.file_name.encode()).hexdigest(), str(pdf.path), pdf.path)
        for pdf in pdfs
        if pdf.path is not None and pdf.path.is_file()
    ]
    if not on_disk:
        return LeftOutReason.PDF_MISSING_ON_DISK
    return min(on_disk)[2]


def split_items(library: Library) -> tuple[Included, dict[str, tuple[str, ...]]]:
    """Split the items into included (item ID -> item, main PDF) and left out by reason."""
    included: Included = {}
    left_out: dict[str, list[str]] = {}
    for item in library.items:
        pdf = main_pdf(item)
        if isinstance(pdf, LeftOutReason):
            left_out.setdefault(str(pdf), []).append(item.item_id)
        else:
            included[item.item_id] = (item, pdf)
    ordered = [str(reason) for reason in LeftOutReason if str(reason) in left_out]
    return included, {reason: tuple(sorted(left_out[reason])) for reason in ordered}
