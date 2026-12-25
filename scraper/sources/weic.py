from .bases import HTMLSource


class WEICSource(HTMLSource):
    def __init__(self):
        super().__init__("WestEndIslamicCenter", headers={
            "Accept": "text/html",
        }, url="https://weicenter.ca/",
        timezone="America/Toronto")
        self.display_name = 'West End Islamic Center'
        self.website = 'https://weicenter.ca/'
        self.address = '12,13-4161 Sladeview Crescent, Mississauga, ON L5L 5R3'
        self.latitude = 43.530700
        self.longitude = -79.718800
        
    def parse(self):
        soup = super().parse()

        # Index the timetable rows by prayer name, so that extra rows (Sunrise,
        # or additional ones during Ramadan) don't shift the prayers around
        cells = {}
        for row in soup.select("table.dptTimetable tr"):
            name = row.select_one("th.prayerName")
            cell = row.select_one("td.jamah")
            if name is None or cell is None:
                continue
            # On Fridays the cell may list the jumas instead of a single Zuhr
            # time, in which case take the first one
            value = cell.select_one("span") or cell
            cells[name.text.strip().lower()] = value.text.strip()

        missing = [prayer for prayer in self._five_prayers if prayer not in cells]
        if missing:
            raise Exception(f"Iqama times not found for: {', '.join(missing)}")
        iqamas = self.generate_iqamas_output(
            [cells[prayer] for prayer in self._five_prayers])

        # Get the tbody after the h1 containing "Friday"
        tbody = soup.select_one("h1:-soup-contains('Friday')").find_next("table")

        # Get all trs in the tbody, and join the text of all tds
        jumas = [" - ".join([td.text.strip() for td in tr.select("td")]) for tr in tbody.select("tr")]

        return iqamas, jumas, self.parse_jumas(jumas)
