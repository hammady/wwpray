import re

from .bases import HTMLSource


class RahmatSource(HTMLSource):
    def __init__(self):
        super().__init__("Rahmat", headers={
            "Accept": "text/html",
        }, url="https://rahmatmasjid.com/",
        timezone="America/Toronto")
        self.display_name = 'Masjid Rahmatul-lil-Alameen'
        self.website = 'https://rahmatmasjid.com/'
        self.address = '205 North Service Rd, Mississauga, ON L5A 1A4'
        # from the Google map embedded on the masjid's contact page
        self.latitude = 43.5737415
        self.longitude = -79.5970762

    @staticmethod
    def _add_meridiem(time_string, morning_hours=()):
        # the site omits AM/PM: times are PM unless the hour is a morning one
        match = re.fullmatch(r"(\d{1,2}):\d{2}", time_string)
        if match is None:
            return time_string
        return f"{time_string} {'AM' if int(match.group(1)) in morning_hours else 'PM'}"

    def parse(self):
        soup = super().parse()

        # one row per label; the old times are commented out, which get_text skips
        rows = {}
        for row in soup.select("table.prayer-times-table tr"):
            cells = row.find_all("td")
            if len(cells) >= 2:
                rows[cells[0].get_text(strip=True).lower()] = " ".join(cells[-1].get_text(" ").split())

        missing = [name for name in self._five_prayers if not rows.get(name)]
        if missing:
            raise Exception(f"No {', '.join(missing)} iqama for source: {self.name}")

        # Maghrib is taken as written, e.g. "Sunset + 3 Mins"
        iqamas = self.generate_iqamas_output([
            self._add_meridiem(rows["fajr"], range(1, 12)),
            self._add_meridiem(rows["zuhr"], (10, 11)),
            self._add_meridiem(rows["asr"]),
            self._add_meridiem(rows["maghrib"]),
            self._add_meridiem(rows["isha"]),
        ])

        jumas = []
        for label, value in rows.items():
            if not label.startswith("jum"):
                continue
            match = re.fullmatch(r"Khutba\w*\s*:?\s*(\d{1,2}:\d{2})\s*Iqama\w*\s*:?\s*(\d{1,2}:\d{2})",
                                 value, re.IGNORECASE)
            if match is None:
                raise Exception(f"Could not read {label} for source: {self.name}")
            # the khutbah goes first since the first time is the one that gets parsed
            khutba, iqama = (self._add_meridiem(time, (10, 11)) for time in match.groups())
            jumas.append(f"{self._counter_labels[len(jumas)]} Prayer: Khutbah {khutba} (Iqama {iqama})")
        if not jumas:
            raise Exception("No jumuah times found for source: " + self.name)

        return iqamas, jumas, self.parse_jumas(jumas)
