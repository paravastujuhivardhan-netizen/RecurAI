"""Optional. Save the original public preview if its bytes match the Vercel manifest."""
from hashlib import sha1
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError

URL = "https://recurai-hackathon.vercel.app/"
EXPECTED = "23e7e9b3234ac5261fe15334f8c30ca6d9476556"


def write_verified(data, folder):
    # Vercel identifies this uploaded file by a SHA-1 content digest.
    if sha1(data).hexdigest() != EXPECTED:
        raise ValueError("The served HTML differs from the recorded deployment. No file saved.")
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "index.html"
    if file.exists() and file.read_bytes() == data:
        return file
    with file.open("xb") as output:
        output.write(data)
    return file


if __name__ == "__main__":
    try:
        with urlopen(URL, timeout=30) as response:
            data = response.read(4_000_000)
        output = write_verified(data, Path(__file__).resolve().parents[1] / "preview")
        print("Matched the original Vercel preview file:", output)
    except (URLError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
