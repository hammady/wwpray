from datetime import datetime

from bs4 import BeautifulSoup
from requests import get as requests_get

from .bases.base import Source


class AlfarooqSource(Source):
    def __init__(self):
        # The home page table gains an extra cell on some days, so read the
        # named fields of the timetable plugin's JSON API instead
        super().__init__("Alfarooq", headers={
            "Accept": "application/json",
        }, url="https://www.masjidfarooq.com/wp-json/dpt/v1/prayertime?filter=today",
        timezone="America/Toronto")
        self.display_name = 'Masjid Al-Farooq'
        self.website = 'https://www.masjidfarooq.com/'
        self.address = '935 Eglinton Ave W, Mississauga, ON L5V 1R6'
        self.latitude = 43.586899
        self.longitude = -79.675926

    def parse(self):
        today = self._response.json()[0]

        # Convert "18:14:00" to "6:14 pm", the format shown on the website
        iqamas = self.generate_iqamas_output([
            datetime.strptime(today[f"{prayer}_jamah"], "%H:%M:%S")
            .strftime("%I:%M %p").lstrip("0").lower()
            for prayer in self._five_prayers
        ])

        # Fetch Juma salah times from the monthly timetable page
        monthly_response = requests_get(
            "https://www.masjidfarooq.com/monthly-timetable/",
            headers={"Accept": "text/html"},
            timeout=(3.05, 6)
        )
        monthly_response.raise_for_status()
        monthly_soup = BeautifulSoup(monthly_response.text, "html.parser")

        # Juma table: figure.wp-block-table > table; title in 1st column, khutbah time in 2nd
        juma_rows = monthly_soup.select("figure.wp-block-table table tbody tr")
        jumas = [
            f"{row.select('td')[0].text.strip()}: {row.select('td')[1].text.strip()}"
            for row in juma_rows
        ]

        return iqamas, jumas, self.parse_jumas(jumas)
