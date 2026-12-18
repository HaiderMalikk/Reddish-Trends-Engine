from datetime import timedelta

from vercel.schedules import schedule


@schedule(
    cron="0 0 * * *",
    timezone="America/New_York",
    max_duration=timedelta(minutes=5),
)
def refresh_analysis():
    from main import perform_general_analysis

    perform_general_analysis()