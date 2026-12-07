"""Builders for fake Kabum offer pages, modelled on the real page (2026-12-07)."""

import json


def kabum_item(**overrides) -> dict:
    item = {
        "code": 208371,
        "available": True,
        "name": "Carregador USB-C de 20W Apple Branco Original - MUVU3BZ/A",
        "friendlyName": "carregador-usb-c-de-20w-apple-branco-original-muvu3bz-a",
        "sellerName": "KaBuM!",
        "category": "Celular & Smartphone/Acessórios para Smartphones",
        "manufacturer": "Apple",
        "image": "https://images1.kabum.com.br/produtos/fotos/208371/x_m.jpg",
        "oldPrice": 166.56,
        "price": 166.56,
        "priceWithDiscount": 129.99,
        "offerDiscount": 13,
        "maxInstallment": "5x de R$ 28,88",
        "quantity": 120,
        "offerDates": {"startDate": 1796317920, "endDate": 1798722000},
    }
    item.update(overrides)
    return item


def kabum_page(items: list[dict], *, page: int = 1, total: int = 1) -> str:
    data = {
        "props": {
            "pageProps": {
                "dataOfferServer": {
                    "data": items,
                    "pagination": {
                        "prev": max(page - 1, 1),
                        "current": page,
                        "next": page + 1,
                        "total": total,
                    },
                    "amount": len(items),
                }
            }
        }
    }
    payload = json.dumps(data, ensure_ascii=False)
    return (
        "<html><head></head><body>"
        f'<script id="__NEXT_DATA__" type="application/json">{payload}</script>'
        "</body></html>"
    )
