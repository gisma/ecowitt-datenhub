"""Dokumentierte Messfelder für die öffentliche Stationsfreigabe.

Quelle: offizielle Ecowitt-API V3, Historienfelder, geprüft am 04.12.2026:
https://doctest.ecowitt.net/device-data-api/getting-device-history-data
Keine Ortszuordnung. Indoor, Batterie, AD-Rohwerte, Funkdiagnose, Kamera und
unbekannte/neue Zusatzfelder sind nicht Teil dieses Messgrößenkatalogs.
"""

FIELDS = {}


def group(prefix, title, variables):
    for key, label in variables.items():
        FIELDS[f'{prefix}.{key}'] = f'{title} · {label}'


group('outdoor', 'Außen', {'temperature': 'Temperatur', 'humidity': 'Luftfeuchte',
                          'temperature_low': 'Temperaturminimum', 'temperature_high': 'Temperaturmaximum',
                          'humidity_low': 'Feuchteminimum', 'humidity_high': 'Feuchtemaximum'})
group('pressure', 'Luftdruck', {'relative': 'Relativ', 'absolute': 'Absolut',
                              'relative_low': 'Relatives Minimum', 'relative_high': 'Relatives Maximum'})
group('wind', 'Wind', {'wind_speed': 'Geschwindigkeit', 'wind_gust': 'Böen', 'wind_direction': 'Richtung'})
group('solar_and_uvi', 'Strahlung', {'solar': 'Solarstrahlung', 'uvi': 'UV-Index'})
for prefix, title in [('rainfall', 'Niederschlag'), ('rainfall_piezo', 'Niederschlag (Piezo)')]:
    group(prefix, title, {'rain_rate': 'Intensität', 'daily': 'Tagessumme', 'event': 'Ereignissumme',
                          'hourly': 'Stundensumme', 'weekly': 'Wochensumme', 'monthly': 'Monatssumme', 'yearly': 'Jahressumme'})
group('lightning', 'Blitze', {'distance': 'Entfernung', 'count': 'Anzahl'})
for channel in range(1, 17):
    group(f'soil_ch{channel}', f'Boden CH{channel}', {'soilmoisture': 'Bodenfeuchte'})
    group(f'soil_moisture_ec_ch{channel}', f'Bodenfeuchte / EC CH{channel}', {
        'soilmoisture': 'Bodenfeuchte', 'temperature': 'Bodentemperatur', 'ec': 'Leitfähigkeit'})
for channel in range(1, 9):
    group(f'temp_and_humidity_ch{channel}', f'Temperatur / Feuchte CH{channel}', {
        'temperature': 'Temperatur', 'humidity': 'Luftfeuchte', 'temperature_low': 'Temperaturminimum',
        'temperature_high': 'Temperaturmaximum', 'humidity_low': 'Feuchteminimum', 'humidity_high': 'Feuchtemaximum'})
    group(f'temp_ch{channel}', f'Temperatur CH{channel}', {
        'temperature': 'Temperatur', 'temperature_low': 'Minimum', 'temperature_high': 'Maximum'})
    group(f'leaf_ch{channel}', f'Blattnässe CH{channel}', {'leaf_wetness': 'Blattnässe'})
for channel in range(1, 5):
    group(f'pm25_ch{channel}', f'Feinstaub CH{channel}', {'pm25': 'PM2,5', 'pm25_low': 'PM2,5 Minimum', 'pm25_high': 'PM2,5 Maximum'})
group('wqt01', 'Wasserqualität', {'ec': 'Leitfähigkeit', 'tds': 'Gelöste Stoffe', 'cod': 'CSB',
                                'toc': 'Organischer Kohlenstoff', 'turb': 'Trübung', 'co2': 'CO₂'})
group('wetness_status', 'Nässe', {'rain_level': 'Regenstatus'})


def measurement_label(field):
    return FIELDS.get(field)
