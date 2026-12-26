"""Fetch two pinned public BPE dictionary files; no document text is uploaded."""
import hashlib,urllib.request
from pathlib import Path
VOCAB={
'cl100k_base':('9b5ad71b2ce5302211f9c61530b329a4922fc6a4','223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7'),
'o200k_base':('fb374d419588a4632f3f557e76b4b70aebbca790','446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d')}
def main():
    cache=Path('cache'); cache.mkdir(exist_ok=True)
    for name,(key,exp) in VOCAB.items():
        url=f'https://openaipublic.blob.core.windows.net/encodings/{name}.tiktoken'
        assert hashlib.sha1(url.encode()).hexdigest()==key
        p=cache/key
        if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==exp: continue
        with urllib.request.urlopen(url, timeout=30) as response: body=response.read()
        if hashlib.sha256(body).hexdigest()!=exp: raise ValueError('Vocabulary SHA256 mismatch; refusing to store.')
        p.write_bytes(body)
if __name__=='__main__': main()
