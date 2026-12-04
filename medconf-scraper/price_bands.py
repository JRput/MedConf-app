"""
price_bands.py — GBP price bands for the directory (UX Brief A §5).

Same semantics in TypeScript: medconf-website/src/lib/price-bands.ts. Keep the three aligned.

SQL (for the directory_events view ticket; fx_rates.rate_to_gbp = GBP per 1 unit of currency):

    price_from_gbp = price_from * fx.rate_to_gbp          -- LEFT JOIN public.fx_rates fx ON fx.currency = <tier currency>
    price_band = CASE
      WHEN price_from IS NULL                  THEN 'unknown'
      WHEN price_from = 0                      THEN 'free'      -- any currency
      WHEN fx.rate_to_gbp IS NULL              THEN 'unknown'   -- no rate for this currency
      WHEN price_from * fx.rate_to_gbp < 100   THEN 'under-100'
      WHEN price_from * fx.rate_to_gbp < 300   THEN '100-300'
      WHEN price_from * fx.rate_to_gbp < 500   THEN '300-500'
      ELSE 'over-500'
    END

Boundaries: exactly 100 -> 100-300, exactly 300 -> 300-500, exactly 500 -> over-500.
"""
from decimal import Decimal
from typing import Mapping, Optional, Union

Number = Union[int, float, Decimal]

BANDS = ("unknown", "free", "under-100", "100-300", "300-500", "over-500")


def band(price_from: Optional[Number], currency: Optional[str],
         rates: Mapping[str, Number]) -> str:
    if price_from is None:
        return "unknown"
    price = Decimal(str(price_from))
    if price == 0:
        return "free"
    rate = rates.get(currency) if currency else None
    if rate is None or Decimal(str(rate)) <= 0:
        return "unknown"
    gbp = price * Decimal(str(rate))
    if gbp < 100:
        return "under-100"
    if gbp < 300:
        return "100-300"
    if gbp < 500:
        return "300-500"
    return "over-500"
