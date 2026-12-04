"""Documented outdoor measurement fields approved for public station releases.

Source: official Ecowitt API v3 historical fields, verified 2026-12-04:
https://doctest.ecowitt.net/device-data-api/getting-device-history-data
No location assignment is implied. Indoor, battery, raw AD values, radio
diagnostics, cameras, and unknown/new fields are excluded from this catalog.
"""

FIELDS = {}
FIELDS_EN = {}


def group(prefix, title_de, title_en, variables):
    for key, (label_de, label_en) in variables.items():
        FIELDS[f'{prefix}.{key}'] = f'{title_de} · {label_de}'
        FIELDS_EN[f'{prefix}.{key}'] = f'{title_en} · {label_en}'


group('outdoor', 'Außen', 'Outdoor', {
    'temperature': ('Temperatur', 'Temperature'),
    'humidity': ('Luftfeuchte', 'Humidity'),
    'temperature_low': ('Temperaturminimum', 'Minimum temperature'),
    'temperature_high': ('Temperaturmaximum', 'Maximum temperature'),
    'humidity_low': ('Feuchteminimum', 'Minimum humidity'),
    'humidity_high': ('Feuchtemaximum', 'Maximum humidity'),
})
group('pressure', 'Luftdruck', 'Pressure', {
    'relative': ('Relativ', 'Relative'),
    'absolute': ('Absolut', 'Absolute'),
    'relative_low': ('Relatives Minimum', 'Relative minimum'),
    'relative_high': ('Relatives Maximum', 'Relative maximum'),
})
group('wind', 'Wind', 'Wind', {
    'wind_speed': ('Geschwindigkeit', 'Speed'),
    'wind_gust': ('Böen', 'Gust'),
    'wind_direction': ('Richtung', 'Direction'),
})
group('solar_and_uvi', 'Strahlung', 'Radiation', {
    'solar': ('Solarstrahlung', 'Solar radiation'),
    'uvi': ('UV-Index', 'UV index'),
})
for prefix, title_de, title_en in [
    ('rainfall', 'Niederschlag', 'Rainfall'),
    ('rainfall_piezo', 'Niederschlag (Piezo)', 'Rainfall (Piezo)'),
]:
    group(prefix, title_de, title_en, {
        'rain_rate': ('Intensität', 'Rate'),
        'daily': ('Tagessumme', 'Daily total'),
        'event': ('Ereignissumme', 'Event total'),
        'hourly': ('Stundensumme', 'Hourly total'),
        'weekly': ('Wochensumme', 'Weekly total'),
        'monthly': ('Monatssumme', 'Monthly total'),
        'yearly': ('Jahressumme', 'Yearly total'),
    })
group('lightning', 'Blitze', 'Lightning', {
    'distance': ('Entfernung', 'Distance'),
    'count': ('Anzahl', 'Count'),
})
for channel in range(1, 17):
    group(f'soil_ch{channel}', f'Boden CH{channel}', f'Soil CH{channel}', {
        'soilmoisture': ('Bodenfeuchte', 'Soil moisture'),
    })
    group(f'soil_moisture_ec_ch{channel}', f'Bodenfeuchte / EC CH{channel}', f'Soil Moisture / EC CH{channel}', {
        'soilmoisture': ('Bodenfeuchte', 'Soil moisture'),
        'temperature': ('Bodentemperatur', 'Soil temperature'),
        'ec': ('Leitfähigkeit', 'Conductivity (EC)'),
    })
for channel in range(1, 9):
    group(f'temp_and_humidity_ch{channel}', f'Temperatur / Feuchte CH{channel}', f'Temp / Humidity CH{channel}', {
        'temperature': ('Temperatur', 'Temperature'),
        'humidity': ('Luftfeuchte', 'Humidity'),
        'temperature_low': ('Temperaturminimum', 'Minimum temperature'),
        'temperature_high': ('Temperaturmaximum', 'Maximum temperature'),
        'humidity_low': ('Feuchteminimum', 'Minimum humidity'),
        'humidity_high': ('Feuchtemaximum', 'Maximum humidity'),
    })
    group(f'temp_ch{channel}', f'Temperatur CH{channel}', f'Temperature CH{channel}', {
        'temperature': ('Temperatur', 'Temperature'),
        'temperature_low': ('Minimum', 'Minimum'),
        'temperature_high': ('Maximum', 'Maximum'),
    })
    group(f'leaf_ch{channel}', f'Blattnässe CH{channel}', f'Leaf Wetness CH{channel}', {
        'leaf_wetness': ('Blattnässe', 'Leaf wetness'),
    })
for channel in range(1, 5):
    group(f'pm25_ch{channel}', f'Feinstaub CH{channel}', f'PM2.5 CH{channel}', {
        'pm25': ('PM2,5', 'PM2.5'),
        'pm25_low': ('PM2,5 Minimum', 'PM2.5 minimum'),
        'pm25_high': ('PM2,5 Maximum', 'PM2.5 maximum'),
    })
group('wqt01', 'Wasserqualität', 'Water Quality', {
    'ec': ('Leitfähigkeit', 'Conductivity (EC)'),
    'tds': ('Gelöste Stoffe', 'Total dissolved solids (TDS)'),
    'cod': ('CSB', 'COD'),
    'toc': ('Organischer Kohlenstoff', 'TOC'),
    'turb': ('Trübung', 'Turbidity'),
    'co2': ('CO₂', 'CO₂'),
})
group('wetness_status', 'Nässe', 'Wetness', {
    'rain_level': ('Regenstatus', 'Rain level'),
})


def measurement_label(field, lang='de'):
    return (FIELDS_EN if lang == 'en' else FIELDS).get(field)
