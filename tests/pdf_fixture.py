"""Small real PDFs with chosen metadata, for the `pdfs` command."""

import pymupdf

XMP = """<?xpacket begin="" id="x"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/" prism:volume="7">
<dc:title><rdf:Alt><rdf:li>Real Title</rdf:li></rdf:Alt></dc:title>
<dc:creator><rdf:Seq><rdf:li>Ada Lovelace</rdf:li><rdf:li>Bob Byron</rdf:li></rdf:Seq></dc:creator>
<dc:publisher>Ship Press</dc:publisher>
<prism:publicationName>Ships</prism:publicationName>
<prism:number>2</prism:number>
<prism:startingPage>3</prism:startingPage><prism:endingPage>9</prism:endingPage>
<prism:coverDate>2011-04-01</prism:coverDate>
<prism:doi>10.1000/real</prism:doi>
</rdf:Description></rdf:RDF></x:xmpmeta>
<?xpacket end="w"?>"""


def write_pdf(path, heading="", small="", xmp="", password="", **metadata):
    """A one-page PDF with `heading` in large type above `small` print."""
    with pymupdf.open() as doc:
        page = doc.new_page()
        if heading:
            page.insert_text((50, 60), heading, fontsize=24)
        if small:
            page.insert_text((50, 100), small, fontsize=9)
        doc.set_metadata(metadata)
        if xmp:
            doc.set_xml_metadata(xmp)
        if password:
            aes = pymupdf.PDF_ENCRYPT_AES_256  # pylint: disable=no-member
            doc.save(path, encryption=aes, user_pw=password)
        else:
            doc.save(path)
    return path
