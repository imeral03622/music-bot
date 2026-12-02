import discord
from discord import app_commands

from data.constants import COLORS
from services.spotify_service import (
    SpotifyAPIError,
    SpotifyAuthenticationError,
    SpotifyPlaylistAccessError,
    SpotifyPlaylistNotFoundError,
    get_spotify_playlist_tracks,
)
from ui.embeds import create_embed


def register_spotify_playlist_test_command(bot):

    @bot.tree.command(
        name="spotify_playlist_test",
        description="Test Spotify playlist API access"
    )
    @app_commands.describe(
        url="Public Spotify playlist URL",
        sort_order="Track sorting order"
    )
    @app_commands.choices(
        sort_order=[
            app_commands.Choice(
                name="Original playlist order",
                value="default"
            ),
            app_commands.Choice(
                name="Newest added first",
                value="added_desc"
            ),
            app_commands.Choice(
                name="Oldest added first",
                value="added_asc"
            )
        ]
    )
    async def spotify_playlist_test(
        interaction: discord.Interaction,
        url: str,
        sort_order: str = "default"
    ):

        await interaction.response.defer(
            thinking=True
        )

        try:

            result = await get_spotify_playlist_tracks(
                url,
                sort_order
            )

        except SpotifyPlaylistAccessError as error:

            await interaction.followup.send(
                embed=create_embed(
                    "Spotify Access Denied",
                    str(error),
                    COLORS["error"]
                )
            )

            return

        except SpotifyAuthenticationError as error:

            await interaction.followup.send(
                embed=create_embed(
                    "Spotify Authentication Error",
                    str(error),
                    COLORS["error"]
                )
            )

            return

        except SpotifyPlaylistNotFoundError as error:

            await interaction.followup.send(
                embed=create_embed(
                    "Playlist Not Found",
                    str(error),
                    COLORS["error"]
                )
            )

            return

        except SpotifyAPIError as error:

            await interaction.followup.send(
                embed=create_embed(
                    "Spotify API Error",
                    str(error),
                    COLORS["error"]
                )
            )

            return

        except Exception as error:

            print(
                f"Spotify playlist test error: {error}"
            )

            await interaction.followup.send(
                embed=create_embed(
                    "Unexpected Error",
                    "Unable to process this Spotify playlist.",
                    COLORS["error"]
                )
            )

            return

        tracks = result["tracks"]

        total = result["total"]

        if not tracks:

            await interaction.followup.send(
                embed=create_embed(
                    "Playlist Loaded",
                    (
                        f"Playlist ID: `{result['playlist_id']}`\n"
                        f"Total playlist items: `{total}`\n\n"
                        "No playable tracks were returned by Spotify API."
                    ),
                    COLORS["info"]
                )
            )

            return

        displayed_tracks = tracks[:10]

        lines = []

        for index, track in enumerate(
            displayed_tracks,
            start=1
        ):

            title = discord.utils.escape_markdown(
                track["name"]
            )

            artists = discord.utils.escape_markdown(
                ", ".join(track["artists"])
            )

            added_at = track["added_at"]

            if added_at:
                added_date = added_at[:10]
            else:
                added_date = "unknown"

            spotify_url = track["spotify_url"]

            lines.append(
                f"**{index}.** [{title}]({spotify_url})\n"
                f"{artists} · Added: `{added_date}`"
            )

        description = "\n\n".join(
            lines
        )

        embed = create_embed(
            "Spotify Playlist API Test",
            description,
            COLORS["success"]
        )

        embed.add_field(
            name="Playlist ID",
            value=f"`{result['playlist_id']}`",
            inline=False
        )

        embed.add_field(
            name="Total playlist items",
            value=str(total),
            inline=True
        )

        embed.add_field(
            name="Retrieved tracks",
            value=str(len(tracks)),
            inline=True
        )

        embed.add_field(
            name="Sort order",
            value=f"`{sort_order}`",
            inline=True
        )

        if len(tracks) > 10:

            embed.set_footer(
                text=(
                    f"Showing 10 of {len(tracks)} retrieved tracks"
                )
            )

        await interaction.followup.send(
            embed=embed
        )