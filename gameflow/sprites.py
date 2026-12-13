"""Pixel-art product pictures generated as SVG.

Every product gets a 16x16 sprite chosen from its category (console, game,
controller, headset, keyboard, mouse, accessory) and coloured with its
brand (PlayStation blue, Xbox green, Nintendo red, PC orange). Games get a
cover colour from the GAMEFLOW palette. A real photo uploaded by an admin
always takes priority over the sprite.
"""

OUTLINE = "#06030D"
WHITE = "#F6F0FF"
ACCENT = "#FFB245"
PALETTE = ["#7A2CF0", "#CC2A9D", "#F75175", "#FC665E", "#FD9146", "#3D1273"]

BRANDS = [
    (("playstation", "dualsense", "pulse", "ps5", "ghost of yotei", "wolverine"), "#2D6BFF"),
    (("xbox", "seagate"), "#21A945"),
    (("nintendo", "switch", "mario", "pokémon", "pokemon", "zelda", "donkey", "duskbloods", "sandisk"), "#E4002B"),
    (("logitech", "razer", "steelseries"), "#FD9146"),
]

SPRITES = {
    "console": [
        "................",
        "................",
        "................",
        "..kkkkkkkkkkkk..",
        ".kaaaaaaaaaaaak.",
        ".kawwaaaaaaaaak.",
        ".kaaaaaaaaaaaak.",
        ".kbbbbbbbbbbbbk.",
        ".kaaaaaaacaacak.",
        ".kaaaaaaaaaaaak.",
        ".kbbbbbbbbbbbbk.",
        "..kkkkkkkkkkkk..",
        "...kk......kk...",
        "................",
        "................",
        "................",
    ],
    "game": [
        "................",
        "...kkkkkkkkkk...",
        "...kbbbbbbbbk...",
        "...kbwbwwbwbk...",
        "...kbbbbbbbbk...",
        "...kcccccccck...",
        "...kccwccwcck...",
        "...kcwwwwwwck...",
        "...kwwkwwkwwk...",
        "...kcwwwwwwck...",
        "...kcwcccwcck...",
        "...kcccccccck...",
        "...kcccccccck...",
        "...kaaaaaaaak...",
        "...kkkkkkkkkk...",
        "................",
    ],
    "controller": [
        "................",
        "................",
        "................",
        "...kkkk..kkkk...",
        "..kaaaakkaaaak..",
        ".kaawaaaaaacaak.",
        ".kawwwaaaacacak.",
        ".kaawaaaaaacaak.",
        ".kaaaabbbbaaaak.",
        ".kaaakk..kkaaak.",
        "..kkk......kkk..",
        "................",
        "................",
        "................",
        "................",
        "................",
    ],
    "headset": [
        "................",
        ".....kkkkkk.....",
        "...kkaaaaaakk...",
        "..kaakkkkkkaak..",
        ".kak........kak.",
        ".kak........kak.",
        ".kak........kak.",
        "kbbak......kabbk",
        "kbcbk......kbcbk",
        "kbcbk......kbcbk",
        "kbcbk......kbcbk",
        "kbbbk......kbbbk",
        ".kkk........kkk.",
        "................",
        "................",
        "................",
    ],
    "keyboard": [
        "................",
        "................",
        "................",
        "................",
        "kkkkkkkkkkkkkkkk",
        "kawawawawawawawk",
        "kaaaaaaaaaaaaaak",
        "kawawawawawawcak",
        "kaaaaaaaaaaaaaak",
        "kaawwwwwwwwwwaak",
        "kbbbbbbbbbbbbbbk",
        "kkkkkkkkkkkkkkkk",
        "................",
        "................",
        "................",
        "................",
    ],
    "mouse": [
        "................",
        ".......kk.......",
        "......kaak......",
        ".....kakcak.....",
        "....kaakcaak....",
        "....kaaaaaak....",
        "....kawaaaak....",
        "....kaaaaaak....",
        "....kaaaaaak....",
        "....kbaaaaak....",
        "....kbbaaabk....",
        ".....kbbbbk.....",
        "......kkkk......",
        "................",
        "................",
        "................",
    ],
    "accessory": [
        "................",
        "....kkkkkk......",
        "....kaaaaakk....",
        "....kawawaaak...",
        "....kawawaaak...",
        "....kaaaaaaak...",
        "....kaaaaaaak...",
        "....kacccccak...",
        "....kacwwwcak...",
        "....kacccccak...",
        "....kaaaaaaak...",
        "....kbbbbbbbk...",
        "....kkkkkkkkk...",
        "................",
        "................",
        "................",
    ],
}

CATEGORY_SPRITE = {1: "console", 2: "game", 3: "controller", 4: "headset", 5: "keyboard", 6: "accessory"}


def _darken(hex_color, factor=0.62):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02X}{:02X}{:02X}".format(int(r * factor), int(g * factor), int(b * factor))


def brand_colour(name):
    lowered = name.lower()
    for keywords, colour in BRANDS:
        if any(k in lowered for k in keywords):
            return colour
    return "#9B8CB8"


def sprite_svg(product_id, name, category_id, size=256):
    """Return the SVG markup of the pixel sprite of a product."""
    kind = CATEGORY_SPRITE.get(category_id, "accessory")
    if kind == "keyboard" and "souris" in name.lower():
        kind = "mouse"
    brand = brand_colour(name)
    if kind == "game":
        # Games: brand colour on the header band, cover in a palette colour
        colours = {"a": brand, "b": brand, "c": PALETTE[product_id % len(PALETTE)]}
    else:
        colours = {"a": brand, "b": _darken(brand), "c": ACCENT}
    colours.update({"k": OUTLINE, "w": WHITE})

    rects = []
    for y, row in enumerate(SPRITES[kind]):
        for x, ch in enumerate(row):
            if ch in colours:
                rects.append(f'<rect x="{x}" y="{y}" width="1.02" height="1.02" fill="{colours[ch]}"/>')
    title = name.replace("&", "&amp;").replace("<", "&lt;")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 20 20" width="{size}" height="{size}" '
        f'shape-rendering="crispEdges" role="img" aria-label="{title}"><title>{title}</title>'
        + "".join(rects) + "</svg>"
    )
