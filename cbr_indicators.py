#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import requests
import xml.etree.ElementTree as ET

def fetch_main_info():
    """
    Запрашивает ключевые индикаторы ЦБ РФ и возвращает их в виде списка строк.
    """
    url = 'https://www.cbr.ru/DailyInfoWebServ/DailyInfo.asmx'
    headers = {
        'Content-Type': 'text/xml; charset=utf-8',
        'SOAPAction': 'http://web.cbr.ru/MainInfoXML'
    }
    body = '''<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
               xmlns:xsd="http://www.w3.org/2001/XMLSchema"
               xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <MainInfoXML xmlns="http://web.cbr.ru/" />
  </soap:Body>
</soap:Envelope>'''

    resp = requests.post(url, data=body, headers=headers, timeout=10)
    resp.raise_for_status()

    ns = {
        'soap': 'http://schemas.xmlsoap.org/soap/envelope/',
        'm':    'http://web.cbr.ru/'
    }
    root = ET.fromstring(resp.content)
    result_elem = root.find('.//m:MainInfoXMLResult', ns)
    raw_xml = result_elem.text or ''.join(
        ET.tostring(ch, encoding='utf-8').decode('utf-8')
        for ch in result_elem
    )

    data_root = ET.fromstring(raw_xml)

    # Теги и их пост-обработка для вывода
    items = [
        ('keyRate',      'Ключевая ставка ЦБ РФ c',    '{}%'),
        ('stavka_ref',   'Ставка рефинансирования c', '{}%'),
        ('Inflation',    'Инфляция↗️ на',                '{}%'),
        ('GoldBaks',     'Международные резервы🌍 на',   '{}$ млрд'),
    ]

    lines = []
    for tag, title, fmt in items:
        element = data_root.find(tag)
        if element is not None:
            date      = element.attrib.get('Date', 'неизвестно')
            raw_value = element.text.strip() if element.text else ''
            value     = fmt.format(raw_value)
            lines.append(f"🔹 {title} {date}: <b>{value}</b>")
        else:
            lines.append(f"🔹 {title}: не найден в ответе")

    return lines


if __name__ == '__main__':
    for line in fetch_main_info():
        print(line)
