import re
from datetime import datetime, timedelta

import pytz

from .bases import HTMLSource
from .bases.sunset import sunset_utc_seconds

TIME = r"\d{1,2}:\d{2}\s*[ap]\.?m\.?"


class DarulArqamSource(HTMLSource):
    def __init__(self):
        super().__init__("DarulArqam", headers={
            "Accept": "text/html",
        }, url="https://darularqammusalla.ca/",
        timezone="America/Toronto")
        self.display_name = 'Darul Arqam Musalla'
        self.website = 'https://darularqammusalla.ca/'
        self.address = '3450 Platinum Dr, Bldg 3445, Unit 2, Mississauga, ON L5M 7N4'
        self.latitude = 43.5370159
        self.longitude = -79.7297757

    def _time_after_sunset(self, minutes):
        today = self._get_current_time_in_timezone(self._timezone).date()
        seconds = sunset_utc_seconds(today, self.latitude, self.longitude) + minutes * 60
        midnight = datetime(today.year, today.month, today.day, tzinfo=pytz.utc)
        # round to the nearest minute
        local = (midnight + timedelta(seconds=seconds + 30)).astimezone(pytz.timezone(self._timezone))
        return f"{local.hour % 12 or 12}:{local.minute:02d} {'am' if local.hour < 12 else 'pm'}"

    def parse(self):
        soup = super().parse()

        heading = soup.find("div", class_="pagelayer-service-heading", string=re.compile("Salah Timings"))
        if heading is None:
            raise Exception("No salah timings found for source: " + self.name)
        text = " ".join(heading.find_next_sibling("div").get_text(" ").split())

        # the prayers come first, then one section per jumuah
        prayers, *juma_sections = re.split(r"(?:First|\d+\s*(?:st|nd|rd|th))\s+Jumm?u?a\w*\s+Salat\s*:?", text,
                                           flags=re.IGNORECASE)

        iqama_times = []
        for label in ["Fajr", "Zuhr", "Asr", "Magh?rib", "Isha"]:
            match = re.search(rf"{label}\s*:\s*(?:({TIME})|(\d+)\s*Min\w*\s+after\s+sunset)",
                              prayers, re.IGNORECASE)
            if match is None:
                raise Exception(f"No {label} iqama found for source: {self.name}")
            clock_time, minutes = match.groups()
            iqama_times.append(clock_time or self._time_after_sunset(int(minutes)))
        iqamas = self.generate_iqamas_output(iqama_times)

        jumas = []
        for label, section in zip(self._counter_labels, juma_sections):
            khutba = re.search(rf"Khutba\w*\s*({TIME})", section, re.IGNORECASE)
            if khutba is None:
                raise Exception(f"No {label} jumuah khutbah found for source: {self.name}")
            # the khutbah goes first since the first time is the one that gets parsed
            juma = f"{label} Prayer: Arabic Khutbah {khutba.group(1)}"
            talk = re.search(rf"Talk in English\s*({TIME})", section, re.IGNORECASE)
            if talk:
                juma += f" (English talk {talk.group(1)})"
            jumas.append(juma)
        if not jumas:
            raise Exception("No jumuah times found for source: " + self.name)

        return iqamas, jumas, self.parse_jumas(jumas)
