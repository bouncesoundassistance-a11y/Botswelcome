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
    for font_name in ["Arial.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def create_welcome_banner(
    member_name,
    avatar_bytes,
    text_pos=(400, 250),
    avatar_pos=(100, 100),
    avatar_size=150,
):
    try:
        base = Image.open("template.png").convert("RGBA")
    except FileNotFoundError:
        base = Image.new("RGBA", (1200, 630), (20, 20, 20, 255))

    if avatar_bytes:
        avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
        avatar = avatar.resize(
            (avatar_size, avatar_size), Image.Resampling.LANCZOS
        )

        mask = Image.new("L", (avatar_size, avatar_size), 0)
        draw_mask = ImageDraw.Draw(mask)
        draw_mask.ellipse((0, 0, avatar_size, avatar_size), fill=255)

        base.paste(avatar, avatar_pos, mask)

    draw = ImageDraw.Draw(base)
    font_large = load_font(50)
    font_small = load_font(30)

    draw.text(
        text_pos, f"ID : {member_name}", fill=(255, 255, 255), font=font_large
    )
    draw.text(
        (text_pos[0], text_pos[1] + 50),
        "CHEAT GAME BY VENOM | EST. 2026-2027",
        fill=(200, 200, 200),
        font=font_small,
    )

    out = io.BytesIO()
    base.save(out, format="PNG")
    out.seek(0)
    return out


@bot.event
async def on_ready():
    print(f"Connecté en tant que {bot.user}")


@bot.event
async def on_member_join(member):
    avatar_asset = member.avatar or member.default_avatar
    avatar_bytes = await avatar_asset.read()
    banner_io = create_welcome_banner(member.name, avatar_bytes)

    channel = discord.utils.get(
        member.guild.text_channels, name="bienvenue"
    )
    if channel:
        await channel.send(
            content=f"Bienvenue sur le serveur, {member.mention} !",
            file=discord.File(banner_io, filename="welcome.png"),
        )


@bot.command()
async def test(ctx):
    member = ctx.author
    avatar_asset = member.avatar or member.default_avatar
    avatar_bytes = await avatar_asset.read()
    banner_io = create_welcome_banner(member.name, avatar_bytes)

    await ctx.send(file=discord.File(banner_io, filename="welcome.png"))


bot.run(os.environ["DISCORD_TOKEN"])
