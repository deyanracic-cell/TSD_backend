SELECT pld.HozOrgan  AS LogCard,
       MAX(pld.TimeVal) AS TimeEntry
FROM dbo.pLogData pld
WHERE pld.HozOrgan  IS NOT NULL
  AND pld.TimeVal BETWEEN {date_from} AND {date_to}
  AND Event in (1, 2)
  AND pld.HozOrgan IN ({cards})
  AND pld.HozOrgan IS NOT NULL
GROUP BY pld.HozOrgan
