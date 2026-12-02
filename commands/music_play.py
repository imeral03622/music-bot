import discord
from discord import app_commands

from commands.command_utils import send_followup_error
from data.constants import COLORS, MESSAGES
from player.player_manager import get_player
from services.autocomplete_service import play_autocomplete
from services.spotify_service import get_spotify_track_query, is_spotify_track_url
from services.youtube_service import get_track_info, search_track
from ui.embeds import create_embed


def register_play_command(bot):

    @bot.tree.command(
        name="play",
        description="Play a song or add it to queue"
    )
    @app_commands.describe(
        query="Song name or YouTube / Spotify URL"
    )
    @app_commands.autocomplete(
        query=play_autocomplete
    )
    async def play(
        interaction: discord.Interaction,
        query: str
    ):

        await interaction.response.defer()

        guild = interaction.guild

        if guild is None or not isinstance(interaction.user, discord.Member):

            await send_followup_error(
                interaction,
                MESSAGES["not_in_voice"]
            )

            return

        member = interaction.user

        if member.voice is None:

            await send_followup_error(
                interaction,
                MESSAGES["not_in_voice"]
            )

            return

        voice_channel = member.voice.channel

        if voice_channel is None:

            await send_followup_error(
                interaction,
                MESSAGES["not_in_voice"]
            )

            return

        player = get_player(guild.id)

        voice_client = guild.voice_client

        if voice_client is None:

            voice_client = await (
                voice_channel.connect()
            )

        if not isinstance(voice_client, discord.VoiceClient):

            await send_followup_error(
                interaction,
                MESSAGES["track_load_error"]
            )

            return

        try:

            if is_spotify_track_url(query):

                spotify_query = await get_spotify_track_query(
                    query
                )

                track = await search_track(
                    spotify_query
                )

            elif query.startswith(
                (
                    "http://",
                    "https://"
                )
            ):

                track = await get_track_info(
                    query
                )

            else:

                track = await search_track(
                    query
                )

        except (discord.HTTPException, OSError, RuntimeError, ValueError) as error:

            print(error)

            await send_followup_error(
                interaction,
                MESSAGES["track_load_error"]
            )

            return

        if voice_client.is_playing():

            player.add_to_queue(
                track
            )

            embed = create_embed(
                "Added to Queue",
                track.title,
                COLORS["success"]
            )

            if track.thumbnail:

                embed.set_thumbnail(
                    url=track.thumbnail
                )

            await interaction.followup.send(
                embed=embed
            )

            return

        loading_message = await interaction.followup.send(
            embed=create_embed(
                "Loading...",
                track.title,
                COLORS["info"]
            ),
            wait=True
        )

        await player.play_song(
            interaction.channel,
            track
        )

        if loading_message is not None:
            await loading_message.delete()