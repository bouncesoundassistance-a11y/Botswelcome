import io
import os
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)


def load_font(size):
    for font_name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def create_welcome_banner(user_name, avatar_bytes, text_pos=(400, 250), footer_pos=(400, 500)):
    try:
        base = Image.open("template.png").convert("RGBA")
    except FileNotFoundError:
        base = Image.new("RGBA"), (1200, 630), (20, 20, 20, 255)

    if avatar_bytes:
        avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((150, 150))
        mask = Image.new("L", (150, 150), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 150, 150), fill=255)
        avatar_x = 100
        avatar_y = 230
        base.paste(avatar, (avatar_x, avatar_y), mask)

    draw = ImageDraw.Draw(base)
    font_large = load_font(50)
    font_small = load_font(30)

    draw.text(text_pos, f"ID: {user_name}", fill=(255, 255, 255), font=font_large)
    draw.text(footer_pos, "CHEAT GAME BY VENOM | EST. 2026-2027", fill=(200, 200, 200), font=font_small)

    out = io.BytesIO()
    base.save(out, format="PNG")
    out.seek(0)
    return out


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")


@bot.event
async def on_member_join(member):
    avatar_asset = member.avatar or member.default_avatar
    avatar_bytes = await avatar_asset.read()
    banner_io = create_welcome_banner(member.name, avatar_bytes)

    channel = discord.utils.get(member.guild.text_channels, name="welcome")
    if channel:
        await channel.send(
            f"Bienvenue sur le serveur, {member.mention} !",
            file=discord.File(banner_io, "welcome.png"),
        )


@bot.command(name="test")
async def test_welcome(ctx, x: int = 400, y: int = 250):
    avatar_asset = ctx.author.avatar or ctx.author.default_avatar
    avatar_bytes = await avatar_asset.read()
    banner_io = create_welcome_banner(ctx.author.name, avatar_bytes, text_pos=(x, y))
    await ctx.send(
        f"Aperçu pour {ctx.author.mention} (position texte : x={x}, y={y})",
        file=discord.File(banner_io, "welcome_test.png"),
    )


bot.run(os.environ["DISCORD_TOKEN"])
