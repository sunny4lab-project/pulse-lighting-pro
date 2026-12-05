"""Select independently which captured channel drives each Director input."""


def choose_metrics(snapshot, energy_channel=0, tempo_channel=0, onset_channel=0):
    snapshot = snapshot or {}
    channels = snapshot.get("channels", {})

    def read(channel, name, default=None):
        if channel:
            return channels.get(channel, {}).get(name, default)
        return snapshot.get(name, default)

    return (read(energy_channel, "energy", 0), read(tempo_channel, "tempo_estimate"),
            read(onset_channel, "last_onset"))
