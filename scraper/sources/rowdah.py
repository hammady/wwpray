import re

from .bases import HTMLSource

TIME = r"\d{1,2}:\d{2}"
PRAYERS = ["FAJR", "ZUHR", "ASR", "MAGHRIB", "ISHA"]


class RowdahSource(HTMLSource):
    def __init__(self):
        # the widget that the masjid website embeds in an iframe
        super().__init__("Rowdah", headers={
            "Accept": "text/html",
        }, url="https://www.prayertimedisplay.com/ptdp/ldt.php?masjid=RWC003",
        timezone="America/Toronto")
        self.display_name = 'Rowdah Centre'
        self.website = 'https://www.rowdahcentre.ca/'
        self.address = '6535 Millcreek Drive, Unit 61, Mississauga, ON L5N 6C1'
        self.latitude = 43.592915
        self.longitude = -79.750327

    def parse(self):
        soup = super().parse()

        # rows are: name, start (or khutbah) time, iqamah time
        rows = {}
        for row in soup.find_all("tr"):
            cells = [list(cell.stripped_strings) for cell in row.find_all(["td", "th"])]
            if len(cells) == 3 and cells[0]:
                # only the first text of a cell is for today: when a time is about
                # to change, tomorrow's is added below it
                rows[cells[0][0].upper()] = [cell[0] if cell else "" for cell in cells[1:]]

        iqamas = self.generate_iqamas_output([self._iqama(rows, prayer) for prayer in PRAYERS])

        jumas = []
        for label in self._counter_labels:
            khutbah, iqamah = rows.get(label.upper(), ["", ""])
            if not re.fullmatch(TIME, khutbah):
                continue
            # the khutbah goes first since the first time is the one that gets parsed
            juma = f"{label} Prayer: Khutbah {self._with_period(khutbah)}"
            if re.fullmatch(TIME, iqamah):
                juma += f", Iqamah {self._with_period(iqamah)}"
            jumas.append(juma)
        if not jumas:
            raise Exception("No jumuah times found for source: " + self.name)

        return iqamas, jumas, self.parse_jumas(jumas)

    def _iqama(self, rows, prayer):
        time = rows.get(prayer, ["", ""])[1]
        if not re.fullmatch(TIME, time):
            raise Exception(f"No {prayer.title()} iqama found for source: {self.name}")
        return self._with_period(time, prayer)

    @staticmethod
    def _with_period(time, prayer="ZUHR"):
        # the widget shows a 12-hour clock without AM/PM; Jumuah is like Zuhr,
        # which can only be in the morning from 10 to 12
        hour = int(time.split(":")[0])
        morning = prayer == "FAJR" or (prayer == "ZUHR" and hour in (10, 11))
        return f"{time} {'AM' if morning else 'PM'}"
