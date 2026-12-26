"""Save the server's current week, so every later step works from files."""

from rep_coach.constant import SNAPSHOT_LISTS, SNAPSHOT_SINGLE, SNAPSHOT_TRIES
from rep_coach.helpers.files import save_json, week_folder
from rep_coach.helpers.logs import log
from rep_coach.server.connection import on_server
from rep_coach.server.reads import call_read, read_all, status_of


async def save_server_data(session, all_data_folder):
    """Save one JSON file per read tool."""
    week = (await status_of(session))["current_week"]
    data_folder = week_folder(all_data_folder, week)
    for file_name, tool in SNAPSHOT_SINGLE.items():
        save_json(data_folder / file_name, await call_read(session, tool))
    for file_name, (tool, args) in SNAPSHOT_LISTS.items():
        save_json(data_folder / file_name, await read_all(session, tool, args))
    log.info("week %d saved to %s", week, data_folder)


def take_snapshot(all_data_folder):
    """Save the server's current week in all_data_folder/week_N/.

    Args:
        all_data_folder: The run's folder with one snapshot per week.
    """
    on_server(lambda session: save_server_data(session, all_data_folder), SNAPSHOT_TRIES)
