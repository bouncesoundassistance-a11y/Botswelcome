import io
import json
import os
from typing import Optional
from aiohttp import web
import threading
import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont, ImageOps

CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "bg_path": "background.png",
    "width": 1920,
    "height": 1080,
    "bg_color": "#18181b",
    "avatar_size": 140,
    "avatar_x": 80,
    "avatar_y": 130,
    "title_text": "ID : {user}",
    "title_x": 260,
    "title_y": 135,
    "title_size": 42,
    "title_color": "#ffffff",
    "sub_text": "MEMBRE #{count}",
    "sub_x": 260,
    "sub_y": 195,
    "sub_size": 24,
    "sub_color": "#e4e4e7",
    "font_path": None,
}


def load_config() -> dict:
    cfg = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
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


def get_font(size: int, font_path: Optional[str] = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if font_path:
        candidates.append(font_path)
    candidates.extend([
        "arial.ttf",
        "DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
    ])
    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def format_placeholders(text: str, member: discord.abc.User, guild: Optional[discord.Guild]) -> str:
    count = guild.member_count if guild and guild.member_count is not None else 0
    return (
        text.replace("{user}", str(member))
        .replace("{username}", member.name)
        .replace("{server}", guild.name if guild else "")
        .replace("{count}", str(count))
    )


async def fetch_avatar(member: discord.abc.User, size: int) -> Image.Image:
    fetch_size = max(128, min(1024, size * 2))
    url = member.display_avatar.replace(size=fetch_size).url
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            resp.raise_for_status()
            data = await resp.read()
    img = Image.open(io.BytesIO(data)).convert("RGBA")
    return ImageOps.fit(img, (size, size), Image.Resampling.LANCZOS)


def make_circle_avatar(avatar: Image.Image) -> Image.Image:
    size = avatar.size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0) + size, fill=255)
    out = avatar.copy()
    out.putalpha(mask)
    return out


async def generate_welcome_image(member: discord.abc.User, guild: Optional[discord.Guild], cfg: dict) -> Image.Image:
    w = int(cfg.get("width", 1000))
    h = int(cfg.get("height", 400))
    bg_color = cfg.get("bg_color", "#18181b")

    base = Image.new("RGBA", (w, h), bg_color)

    bg_path = cfg.get("bg_path")
    if bg_path and os.path.exists(bg_path):
        bg = Image.open(bg_path).convert("RGBA")
        bg_fitted = ImageOps.fit(bg, (w, h), Image.Resampling.LANCZOS)
        base.alpha_composite(bg_fitted, (0, 0))

    avatar_size = int(cfg.get("avatar_size", 140))
    avatar_x = int(cfg.get("avatar_x", 80))
    avatar_y = int(cfg.get("avatar_y", 130))

    try:
        avatar = await fetch_avatar(member, avatar_size)
        circle_avatar = make_circle_avatar(avatar)
        base.alpha_composite(circle_avatar, (avatar_x, avatar_y))
    except Exception as e:
        print(f"Erreur chargement avatar : {e}")

    draw = ImageDraw.Draw(base)

    title_text = format_placeholders(str(cfg.get("title_text", "BIENVENUE {user}")), member, guild)
    title_font = get_font(int(cfg.get("title_size", 42)), cfg.get("font_path"))
    draw.text(
        (int(cfg.get("title_x", 260)), int(cfg.get("title_y", 135))),
        title_text,
        font=title_font,
        fill=cfg.get("title_color", "#ffffff"),
    )

    sub_text = format_placeholders(str(cfg.get("sub_text", "MEMBRE #{count}")), member, guild)
    sub_font = get_font(int(cfg.get("sub_size", 24)), cfg.get("font_path"))
    draw.text(
        (int(cfg.get("sub_x", 260)), int(cfg.get("sub_y", 195))),
        sub_text,
        font=sub_font,
        fill=cfg.get("sub_color", "#e4e4e7"),
    )

    return base.convert("RGB")


async def send_preview(ctx: commands.Context) -> None:
    img = await generate_welcome_image(ctx.author, ctx.guild, config)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    await ctx.send(file=discord.File(buf, filename="preview.png"))


@bot.event
async def on_ready():
    print(f"Connecté en tant que {bot.user}")


@bot.event
async def on_member_join(member: discord.Member):
    channel = discord.utils.get(member.guild.text_channels, name="bienvenue")
    if channel is None:
        channel = member.guild.system_channel
    if channel is None:
        return

    img = await generate_welcome_image(member, member.guild, config)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    await channel.send(file=discord.File(buf, filename="welcome.png"))


@bot.command(name="image")
async def cmd_image(ctx: commands.Context):
    if not ctx.message.attachments:
        await ctx.send("Merci de joindre une image avec la commande `!image`.")
        return

    attachment = ctx.message.attachments[0]
    ext = os.path.splitext(attachment.filename or "")[1].lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"} and not (
        attachment.content_type and attachment.content_type.startswith("image/")
    ):
        await ctx.send("Le fichier joint doit être une image (PNG, JPG, WEBP).")
        return

    save_path = f"background{ext if ext in {'.png', '.jpg', '.jpeg', '.webp'} else '.png'}"
    await attachment.save(save_path)
    config["bg_path"] = save_path
    save_config(config)
    await ctx.send(f"Arrière-plan mis à jour (`{save_path}`).")


@bot.command(name="taille")
async def cmd_taille(ctx: commands.Context, delta: int):
    new_size = max(32, min(1024, int(config.get("avatar_size", 140)) + delta))
    config["avatar_size"] = new_size
    save_config(config)
    await ctx.send(f"Taille de l'avatar : `{new_size}px`.")
    await send_preview(ctx)


@bot.command(name="taille_canevas")
async def cmd_taille_canevas(ctx: commands.Context, width: int, height: int):
    if width < 200 or width > 22000 or height < 150 or height > 22000:
        await ctx.send("Dimensions invalides (largeur : 200 à 22000, hauteur : 150 à 22000).")
        return
    config["width"] = width
    config["height"] = height
    save_config(config)
    await ctx.send(f"Taille du canevas mise à jour : `{width}x{height}px`.")
    await send_preview(ctx)


@bot.command(name="deplacer")
async def cmd_deplacer(ctx: commands.Context, direction: str, pas: int):
    d = direction.lower()
    x = int(config.get("avatar_x", 80))
    y = int(config.get("avatar_y", 130))

    if d in {"d", "droite", "right"}:
        x += pas
    elif d in {"g", "gauche", "left"}:
        x -= pas
    elif d in {"m", "haut", "up"}:
        y -= pas
    elif d in {"b", "bas", "down"}:
        y += pas
    else:
        await ctx.send("Direction invalide. Utilise `d`, `g`, `m` ou `b`.")
        return

    config["avatar_x"] = x
    config["avatar_y"] = y
    save_config(config)
    await ctx.send(f"Position de l'avatar : `x={x}, y={y}`.")
    await send_preview(ctx)


@bot.command(name="police")
async def cmd_police(ctx: commands.Context, cible: str, delta: int):
    c = cible.lower()
    if c in {"titre", "title"}:
        val = max(10, min(200, int(config.get("title_size", 42)) + delta))
        config["title_size"] = val
        save_config(config)
        await ctx.send(f"Taille du titre : `{val}px`.")
    elif c in {"sous", "sub", "texte"}:
        val = max(10, min(200, int(config.get("sub_size", 24)) + delta))
        config["sub_size"] = val
        save_config(config)
        await ctx.send(f"Taille du sous-texte : `{val}px`.")
    else:
        await ctx.send("Cible invalide. Utilise `titre` ou `sous`.")
        return
    await send_preview(ctx)


@bot.command(name="deplacer_texte")
async def cmd_deplacer_texte(ctx: commands.Context, cible: str, direction: str, pas: int):
    c = cible.lower()
    d = direction.lower()

    if c in {"titre", "title"}:
        xk, yk = "title_x", "title_y"
    elif c in {"sous", "sub", "texte"}:
        xk, yk = "sub_x", "sub_y"
    else:
        await ctx.send("Cible invalide. Utilise `titre` ou `sous`.")
        return

    x = int(config.get(xk, 260))
    y = int(config.get(yk, 150))

    if d in {"d", "droite", "right"}:
        x += pas
    elif d in {"g", "gauche", "left"}:
        x -= pas
    elif d in {"m", "haut", "up"}:
        y -= pas
    elif d in {"b", "bas", "down"}:
        y += pas
    else:
        await ctx.send("Direction invalide. Utilise `d`, `g`, `m` ou `b`.")
        return

    config[xk] = x
    config[yk] = y
    save_config(config)
    await ctx.send(f"Position `{c}` : `x={x}, y={y}`.")
    await send_preview(ctx)


@bot.command(name="couleur")
async def cmd_couleur(ctx: commands.Context, cible: str, hex_color: str):
    color = hex_color.strip()
    if not color.startswith("#"):
        color = f"#{color}"
    if len(color) not in {4, 7}:
        await ctx.send("Couleur hex invalide (exemple : `#ffffff` ou `#0055ff`).")
        return

    c = cible.lower()
    if c in {"titre", "title"}:
        config["title_color"] = color
    elif c in {"sous", "sub", "texte"}:
        config["sub_color"] = color
    elif c in {"fond", "bg"}:
        config["bg_color"] = color
        config["bg_path"] = None
    else:
        await ctx.send("Cible invalide. Utilise `titre`, `sous` ou `fond`.")
        return

    save_config(config)
    await ctx.send(f"Couleur de `{c}` mise à jour : `{color}`.")
    await send_preview(ctx)


@bot.command(name="texte")
async def cmd_texte(ctx: commands.Context, cible: str, *, nouveau_texte: str):
    c = cible.lower()
    if c in {"titre", "title"}:
        config["title_text"] = nouveau_texte
    elif c in {"sous", "sub"}:
        config["sub_text"] = nouveau_texte
    else:
        await ctx.send("Cible invalide. Utilise `titre` ou `sous`.")
        return

    save_config(config)
    await ctx.send(f"Texte de `{c}` mis à jour.")
    await send_preview(ctx)


@bot.command(name="sauvegarder")
async def cmd_sauvegarder(ctx: commands.Context):
    save_config(config)
    await ctx.send("Configuration sauvegardée dans `config.json`.")


@bot.command(name="test")
async def cmd_test(ctx: commands.Context):
    await send_preview(ctx)


TOKEN = os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN_BOT_DI")
if not TOKEN:
    raise RuntimeError("Variable d'environnement DISCORD_TOKEN ou TOKEN_BOT_DI manquante.")

async def health_check(request):
    return web.Response(text="OK")


def start_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    web.run_app(app, port=8080)


threading.Thread(target=start_server, daemon=True).start()



bot.run(TOKEN)
