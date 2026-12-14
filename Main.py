import io
import json
import os
import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont

CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "bg_path": "background.png",
    "width": 1000,
    "height": 400,
    "bg_color": "#18181b",
    "avatar_size": 140,
    "avatar_x": 80,
    "avatar_y": 130,
    "title_text": "BIENVENUE {user}",
    "title_x": 260,
    "title_y": 135,
    "title_size": 42,
    "title_color": "#ffffff",
    "sub_text": "ID : {id} | MEMBRE #{count}",
    "sub_x": 260,
    "sub_y": 195,
    "sub_size": 24,
    "sub_color": "#e4e4e7",
    "font_path": None,  # Optionnel : chemin vers un fichier .ttf
}


def load_config() -> dict:
    cfg = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            cfg.update(data)
    return cfg


def save_config(cfg: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4, ensure_ascii=False)


config = load_config()

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)


def get_font(size: int, font_path: str | None) -> ImageFont.ImageFont:
    candidates = [font_path] if font_path else []
    candidates += [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\segoeui.ttf",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


async def fetch_avatar(member: discord.Member, size: int) -> Image.Image:
    asset = member.display_avatar.replace(size=max(128, size * 2), format="png")
    async with aiohttp.ClientSession() as session:
        async with session.get(str(asset)) as resp:
            resp.raise_for_status()
            raw = await resp.read()
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    img = img.resize((size, size), Image.Resampling.LANCZOS)

    mask = Image.new("L", (size, size), 0)
    draw_mask = ImageDraw.Draw(mask)
    draw_mask.ellipse((0, 0, size, size), fill=255)

    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def format_placeholders(text: str, member: discord.Member) -> str:
    return (
        text.replace("{user}", member.display_name)
        .replace("{username}", member.name)
        .replace("{id}", str(member.id))
        .replace("{server}", member.guild.name)
        .replace("{count}", str(member.guild.member_count))
    )


async def generate_welcome_image(member: discord.Member, cfg: dict) -> io.BytesIO:
    w = int(cfg["width"])
    h = int(cfg["height"])

    bg_path = cfg.get("bg_path")
    if bg_path and os.path.exists(bg_path):
        base = Image.open(bg_path).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
    else:
        base = Image.new("RGBA", (w, h), cfg["bg_color"])

    # Avatar
    av_size = max(24, int(cfg["avatar_size"]))
    avatar = await fetch_avatar(member, av_size)
    base.paste(avatar, (int(cfg["avatar_x"]), int(cfg["avatar_y"])), avatar)

    # Textes
    draw = ImageDraw.Draw(base)

    title_str = format_placeholders(cfg["title_text"], member)
    title_font = get_font(max(8, int(cfg["title_size"])), cfg.get("font_path"))
    draw.text(
        (int(cfg["title_x"]), int(cfg["title_y"])),
        title_str,
        fill=cfg["title_color"],
        font=title_font,
    )

    sub_str = format_placeholders(cfg["sub_text"], member)
    sub_font = get_font(max(8, int(cfg["sub_size"])), cfg.get("font_path"))
    draw.text(
        (int(cfg["sub_x"]), int(cfg["sub_y"])),
        sub_str,
        fill=cfg["sub_color"],
        font=sub_font,
    )

    buf = io.BytesIO()
    base.save(buf, format="PNG")
    buf.seek(0)
    return buf


async def send_preview(ctx: commands.Context, caption: str = "") -> None:
    buf = await generate_welcome_image(ctx.author, config)
    file = discord.File(fp=buf, filename="welcome.png")
    await ctx.send(content=caption or None, file=file)


@bot.event
async def on_ready():
    print(f"Connecté en tant que {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_member_join(member: discord.Member):
    channel = member.guild.system_channel
    if channel is None:
        for ch in member.guild.text_channels:
            if ch.permissions_for(member.guild.me).send_messages:
                channel = ch
                break
    if channel is not None:
        buf = await generate_welcome_image(member, config)
        file = discord.File(fp=buf, filename="welcome.png")
        await channel.send(content=f"Bienvenue {member.mention} !", file=file)


# --- COMMANDES ---

@bot.command(name="test")
async def cmd_test(ctx: commands.Context):
    """Affiche un aperçu de la bannière avec tes réglages actuels."""
    await send_preview(ctx, "Aperçu actuel (`!sauvegarder` pour enregistrer sur disque) :")


@bot.command(name="image")
async def cmd_image(ctx: commands.Context):
    """Définit l'image d'arrière-plan à partir d'une pièce jointe."""
    if not ctx.message.attachments:
        await ctx.send("Joins une image avec la commande `!image`.")
        return
    att = ctx.message.attachments[0]
    if not (att.content_type and att.content_type.startswith("image/")):
        await ctx.send("Le fichier joint doit être une image.")
        return

    ext = os.path.splitext(att.filename)[1].lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        ext = ".png"
    save_path = f"background{ext}"
    await att.save(save_path)
    config["bg_path"] = save_path
    await send_preview(ctx, f"Arrière-plan mis à jour (`{save_path}`).")


@bot.command(name="taille")
async def cmd_taille(ctx: commands.Context, delta: int):
    """Ajuste la taille de l'avatar (+100 agrandit, -50 rétrécit)."""
    config["avatar_size"] = max(24, int(config["avatar_size"]) + delta)
    await send_preview(ctx, f"Taille de l'avatar : `{config['avatar_size']}px`")


@bot.command(name="police")
async def cmd_police(ctx: commands.Context, cible: str, delta: int):
    """Ajuste la taille de la police ('titre' ou 'sous') : !police titre +10 ou !police sous -5."""
    cible = cible.lower()
    if cible in {"titre", "title"}:
        config["title_size"] = max(8, int(config["title_size"]) + delta)
        await send_preview(ctx, f"Taille du titre : `{config['title_size']}px`")
    elif cible in {"sous", "sub", "texte"}:
        config["sub_size"] = max(8, int(config["sub_size"]) + delta)
        await send_preview(ctx, f"Taille du sous-titre : `{config['sub_size']}px`")
    else:
        await ctx.send("Utilise `!police titre +10` ou `!police sous -5`.")


@bot.command(name="couleur")
async def cmd_couleur(ctx: commands.Context, cible: str, hex_color: str):
    """Change la couleur ('titre', 'sous' ou 'fond') avec un code hex (#ff00aa)."""
    if not hex_color.startswith("#"):
        hex_color = "#" + hex_color
    cible = cible.lower()
    if cible in {"titre", "title"}:
        config["title_color"] = hex_color
        await send_preview(ctx, f"Couleur du titre : `{hex_color}`")
    elif cible in {"sous", "sub", "texte"}:
        config["sub_color"] = hex_color
        await send_preview(ctx, f"Couleur du sous-titre : `{hex_color}`")
    elif cible in {"fond", "bg"}:
        config["bg_color"] = hex_color
        config["bg_path"] = ""
        await send_preview(ctx, f"Couleur de fond : `{hex_color}`")
    else:
        await ctx.send("Utilise `!couleur titre #ffffff`, `!couleur sous #cccccc` ou `!couleur fond #111111`.")


@bot.command(name="texte")
async def cmd_texte(ctx: commands.Context, cible: str, *, nouveau_texte: str):
    """Modifie le texte ('titre' ou 'sous'). Variables : {user}, {username}, {id}, {server}, {count}."""
    cible = cible.lower()
    if cible in {"titre", "title"}:
        config["title_text"] = nouveau_texte
        await send_preview(ctx, "Titre mis à jour.")
    elif cible in {"sous", "sub"}:
        config["sub_text"] = nouveau_texte
        await send_preview(ctx, "Sous-titre mis à jour.")
    else:
        await ctx.send("Utilise `!texte titre Mon titre {user}` ou `!texte sous ID : {id}`.")


# Déplacement avatar : droite/gauche (d / g) et monter/descendre (m / b)
@bot.command(name="d")
async def cmd_droite(ctx: commands.Context, pas: int = 20):
    """Déplace l'avatar vers la droite (ex: !d 55)."""
    config["avatar_x"] = int(config["avatar_x"]) + abs(pas)
    await send_preview(ctx, f"Avatar X : `{config['avatar_x']}`")


@bot.command(name="g")
async def cmd_gauche(ctx: commands.Context, pas: int = 20):
    """Déplace l'avatar vers la gauche (ex: !g 55)."""
    config["avatar_x"] = int(config["avatar_x"]) - abs(pas)
    await send_preview(ctx, f"Avatar X : `{config['avatar_x']}`")


@bot.command(name="m")
async def cmd_monter(ctx: commands.Context, pas: int = 20):
    """Monte l'avatar vers le haut (ex: !m 20)."""
    config["avatar_y"] = int(config["avatar_y"]) - abs(pas)
    await send_preview(ctx, f"Avatar Y : `{config['avatar_y']}`")


@bot.command(name="b")
async def cmd_descendre(ctx: commands.Context, pas: int = 20):
    """Descend l'avatar vers le bas (ex: !b 20)."""
    config["avatar_y"] = int(config["avatar_y"]) + abs(pas)
    await send_preview(ctx, f"Avatar Y : `{config['avatar_y']}`")


# Déplacement texte ('titre' ou 'sous') : !deplacer titre d 30 / !deplacer sous b 15
@bot.command(name="deplacer")
async def cmd_deplacer_texte(ctx: commands.Context, cible: str, direction: str, pas: int = 20):
    """Déplace un texte ('titre' ou 'sous') avec direction d/g/m/b et un pas."""
    cible = cible.lower()
    direction = direction.lower()
    pas = abs(pas)

    if cible in {"titre", "title"}:
        xk, yk = "title_x", "title_y"
    elif cible in {"sous", "sub"}:
        xk, yk = "sub_x", "sub_y"
    else:
        await ctx.send("Utilise `!deplacer titre d 20` ou `!deplacer sous b 10`.")
        return

    if direction == "d":
        config[xk] = int(config[xk]) + pas
    elif direction == "g":
        config[xk] = int(config[xk]) - pas
    elif direction == "m":
        config[yk] = int(config[yk]) - pas
    elif direction == "b":
        config[yk] = int(config[yk]) + pas
    else:
        await ctx.send("Direction invalide : utilise `d` (droite), `g` (gauche), `m` (monter) ou `b` (descendre).")
        return

    await send_preview(ctx, f"{cible} -> X: `{config[xk]}`, Y: `{config[yk]}`")


@bot.command(name="sauvegarder")
async def cmd_sauvegarder(ctx: commands.Context):
    """Sauvegarde définitivement la configuration dans config.json."""
    save_config(config)
    await ctx.send("Configuration sauvegardée dans `config.json`. Elle restera active même lors des prochaines arrivées ou redémarrages.")


TOKEN = os.getenv("DISCORD_TOKEN") or "TON_TOKEN_BOT_ICI"
bot.run(TOKEN)
