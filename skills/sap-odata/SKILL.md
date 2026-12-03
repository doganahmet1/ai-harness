---
name: sap-odata
description: SAP OData V2/V4 sorguları, Gateway, Fiori/UI5 binding ve sık hatalar
triggers: odata, $filter, $expand, $select, gateway, fiori, ui5, sapui5, cds view, segw, işlem kod
---
SAP OData / Fiori sorularında:

**Sorgu seçenekleri (V2):**
- `$filter=Status eq 'A' and Amount gt 1000` — operatörler: eq, ne, gt, ge, lt, le, and, or, not
- Metin: `substringof('ABC', Name)` (V2), `contains(Name,'ABC')` (V4); `startswith(Name,'A')`
- Tarih (V2): `CreatedOn ge datetime'2026-01-01T00:00:00'`; V4: `CreatedOn ge 2026-01-01`
- GUID (V2): `Id eq guid'...'`
- `$expand=ToItems` (navigation property), `$select=Id,Name`, `$orderby=Name desc`, `$top=50&$skip=100`,
  `$inlinecount=allpages` (V2) / `$count=true` (V4), `$format=json`
- Tek kayıt: `/OrderSet('4500012345')`; bileşik anahtar: `/ItemSet(OrderId='45',ItemNo='10')`

**Gateway işlem kodları:** SEGW (servis projesi), /IWFND/MAINT_SERVICE (servis kaydı/aktivasyon),
/IWFND/GW_CLIENT (test), /IWFND/ERROR_LOG ve /IWBEP/ERROR_LOG (hatalar), /IWFND/CACHE_CLEANUP (metadata önbelleği).

**UI5 binding:** `<Text text="{/customer/name}"/>` (varsayılan model, mutlak yol), adlandırılmış model `{modelAdi>/yol}`,
liste: `items="{path: '/OrderSet', parameters: {expand: 'ToItems'}}"`, formatter: `text="{path: 'Amount', formatter: '.formatter.currency'}"`.

**Sık hatalar:**
- 403 CSRF: POST/PUT/DELETE öncesi `X-CSRF-Token: Fetch` ile GET.
- Metadata değişikliği görünmüyor: /IWFND/CACHE_CLEANUP + tarayıcı önbelleği.
- `$expand` yavaşsa: gerekmeyen alanları `$select` ile kıs, deep entity yerine ayrı çağrı.
- Tarih alanında saat dilimi kayması: Edm.DateTime UTC döner; UI5'te `UTC: true` format seçeneği.

Cevaplarda örnek URL/kod ver; sistem ve sürüm (V2/V4, S/4HANA/ECC) belirsizse varsayımını belirt.
