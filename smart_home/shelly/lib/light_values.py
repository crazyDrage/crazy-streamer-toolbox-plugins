class LightValues:
    """The light fields as the streamer types them (empty = leave as it is), checked and turned into numbers."""

    @staticmethod
    def number(text: object, what: str, low: float, high: float) -> float | None:
        value = str(text if text is not None else "").strip().removesuffix("%").strip()
        if not value:
            return None
        try:
            number = float(value.replace(",", "."))
        except ValueError:
            raise ValueError(f"{what} must be a number, not {value!r}") from None
        if not low <= number <= high:
            raise ValueError(f"{what} must be between {low:g} and {high:g}, not {number:g}")
        return number

    @staticmethod
    def rgb(text: object) -> list[int] | None:
        """[r, g, b] from #RRGGBB (a colour picker's alpha is dropped), or None when empty."""
        value = str(text if text is not None else "").strip().lstrip("#")
        if not value:
            return None
        if len(value) not in (6, 8) or any(c not in "0123456789abcdefABCDEF" for c in value):
            raise ValueError(f"The colour must look like #FF8800, not {text!r}")
        return [int(value[i:i + 2], 16) for i in (0, 2, 4)]
