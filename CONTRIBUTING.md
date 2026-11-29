# Contributing to Seivings

## Development setup

```bash
git clone https://github.com/Ismaelnrj/Seivings.git
cd Seivings
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev,mcp]"
pytest
```

RapidOCR installs with pip. Tesseract is optional; the tests that cover it are skipped when it is missing. Tests never call the paid API: Claude engine tests use a fake client. To run the one live test, set `SEIVINGS_LIVE=1` and `ANTHROPIC_API_KEY`.

## Good first contributions

- A screenshot that Seivings reads badly, together with the text it should produce. Only share images you have the right to share and that contain nothing private.
- Accuracy improvements, measured with `python benchmarks/bench.py` (local engine, free) or `python benchmarks/whole_picture.py --run` (Claude engine, costs about $0.10) before and after your change.
- Support for more document formats.

## Pull requests

- Keep each pull request to one change, and add or update a test for it.
- Run `pytest` before opening it.
- Explain what changed and why in the description.

## Licensing of contributions

Seivings is licensed under FSL-1.1-ALv2 (see [LICENSE.md](LICENSE.md)). By submitting a contribution you confirm that you wrote it or otherwise have the right to submit it, and you agree that it is licensed under the same terms as the project, including the Apache 2.0 future license grant, and that the maintainer may distribute it under other license terms in the future.
