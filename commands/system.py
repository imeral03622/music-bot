import discord

from data.constants import COLORS
from ui.embeds import create_embed


def register_system_commands(bot):

    @bot.tree.command(
        name="help",
        description="Show all commands"
    )
    async def help_command(
        interaction: discord.Interaction
    ):

        embed = create_embed(
            "Music Bot Commands",
            color=COLORS["info"]
        )

        embed.add_field(
            name="/play",
            value="Play song or add to queue",
            inline=False
        )

        embed.add_field(
            name="/spotify_playlist_test",
            value="Test Spotify playlist API access",
            inline=False
        )

        embed.add_field(
            name="/queue",
            value="Show queue",
            inline=False
        )

        embed.add_field(
            name="/nowplaying",
            value="Current song",
            inline=False
        )

        embed.add_field(
            name="/skip",
            value="Skip current song",
            inline=False
        )

        embed.add_field(
            name="/remove",
            value="Remove track from queue",
            inline=False
        )

        embed.add_field(
            name="/clear",
            value="Clear queue",
            inline=False
        )

        embed.add_field(
            name="/repeat",
            value="Toggle repeat mode",
            inline=False
        )

        embed.add_field(
            name="/stop",
            value="Stop playback",
            inline=False
        )

        embed.add_field(
            name="/leave",
            value="Disconnect bot",
            inline=False
        )

        await interaction.response.send_message(
            embed=embed
        )