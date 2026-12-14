"""The contact sheet: small, numbered, shaped like its inputs."""

from PIL import Image

from seivings import cli
from seivings.sheet import WIDTH, make_sheet, sheet_tokens
from seivings.tokens import image_tokens


def screens(n, size=(1920, 1080)):
    return [Image.new("RGB", size, (240, 240 - 20 * i, 230)) for i in range(n)]


def test_six_full_hd_screens_cost_a_few_percent():
    shots = screens(6)
    sheet = make_sheet(shots)
    full = sum(image_tokens(*s.size) for s in shots)
    assert sheet.width == WIDTH
    assert sheet_tokens(sheet) < 0.05 * full  # about 308 against about 16,146


def test_phone_screens_get_tall_tiles_within_bounds():
    sheet = make_sheet(screens(3, (1170, 2532)))
    assert sheet.height > sheet.width  # portrait inputs, portrait tiles
    assert sheet.height < 3 * sheet.width


def test_tiles_are_numbered():
    sheet = make_sheet(screens(2))
    # the label box of tile 1 sits in its top left corner and is dark
    r, g, b = sheet.getpixel((10, 10))
    assert r < 60 and g < 60 and b < 60


def test_command_writes_the_sheet(tmp_path, capsys):
    paths = []
    for i, im in enumerate(screens(2)):
        p = tmp_path / f"s{i}.png"
        im.save(p)
        paths.append(str(p))
    out = tmp_path / "sheet.png"
    cli.main(["--sheet", str(out), "--quiet", *paths])
    assert Image.open(out).width == WIDTH
    printed = capsys.readouterr().out
    assert "==> 1. " in printed and "==> 2. " in printed  # text tied to its tile
