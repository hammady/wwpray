import re

from .bases import HTMLSource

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
        # maps apps turn the coordinates into a neighbouring street address
        # (3910 Eglinton Ave W), so directions search for the musalla instead
        self.directions = 'Darul Arqam Musalla, 3450 Platinum Dr, Mississauga, ON L5M 7N4'

    def parse(self):
        soup = super().parse()

        heading = soup.find("div", class_="pagelayer-service-heading", string=re.compile("Salah Timings"))
        if heading is None:
            raise Exception("No salah timings found for source: " + self.name)
        text = " ".join(heading.find_next_sibling("div").get_text(" ").split())

        # the prayers come first, then one section per jumuah
        prayers, *juma_sections = re.split(r"(?:First|\d+\s*(?:st|nd|rd|th))\s+Jumm?u?a\w*\s+Salat\s*:?", text,
                                           flags=re.IGNORECASE)

        # Maghrib is taken as written, e.g. "3 Minutes after sunset"
        match = re.search(rf"Fajr\s*:\s*({TIME})\s*Zuhr\s*:\s*({TIME})\s*Asr\s*:\s*({TIME})"
                          rf"\s*Magh?rib\s*:\s*(.+?)\s*Isha\s*:\s*({TIME})", prayers, re.IGNORECASE)
        if match is None:
            raise Exception("Could not read the iqamas for source: " + self.name)
        iqamas = self.generate_iqamas_output(list(match.groups()))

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
