"""Check the real app imports, KDF and PDF reader without opening a vault."""
import asyncio


def main():
    import uvicorn
    import pymupdf
    from PIL import Image
    from . import app, exports, assistant, note_exports, network
    from .passwords import derive
    from .pdf_text import extract
    if derive("test",b"A"*16).hex()!="a550e8b103e71cd5cd9d2c8c29c081657362245eff81858e75d9877a8655f22c":
        raise RuntimeError("Argon2id compatibility check failed.")
    with pymupdf.open() as document:
        document.new_page().insert_text((60,60),"BlackBoxBrain")
        data=document.tobytes()
    result=asyncio.run(extract(data,1))
    if result["pages"][0]["text"]!="BlackBoxBrain":
        raise RuntimeError("PDF text check failed.")
    print("BlackBoxBrain environment OK. Application imports, password derivation and PDF reading passed.")


if __name__=="__main__":
    main()
