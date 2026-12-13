import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont
import io
import os

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

def create_welcome_banner(user_name, avatar_bytes):
    try:
        base = Image.open("template.png").convert("RGBA")
    except FileNotFoundError:
        base = Image.new("RGBA", (1200, 630), (20, 20, 20, 255))
    
    draw = ImageDraw.Draw(base)
    font_large = ImageFont.truetype("arial.ttf", 40)
    font_small = ImageFont.truetype("arial.ttf", 25)
    
    draw.text((50, 50), f"ID: {user_name}", fill=(255, 255, 255), font=font_large)
    draw.text((50, 550), "CHEAT GAME BY VENOM | EST. 2026-2027", fill=(200, 200, 200), font=font_small)
    
    out = io.BytesIO()
    base.save(out, format="PNG")
    out.seek(0)
    return out

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')

@bot.event
async def on_member_join(member):
    avatar_asset = member.avatar.url if member.avatar else member.default_avatar.url
    banner_io = create_welcome_banner(member.name, None)
    
    channel = discord.utils.get(member.guild.text_channels, name="welcome")
    if channel:
        await channel.send(f"Bienvenue sur le serveur, {member.mention} !", file=discord.File(banner_io, "welcome.png"))

bot.run(os.environ['DISCORD_TOKEN'])
