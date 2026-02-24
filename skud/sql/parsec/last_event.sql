SELECT
  P.CardNumber as LogCard,
  MAX(L.TranDateTime) as TimeEntry
FROM [ParsecDB].[dbo].[TransLog] as L
LEFT JOIN [ParsecDB].[dbo].[Personel] as P ON P.[ID_USER] = L.[TranUserId]
WHERE P.CardNumber IN ({cards})
  AND L.TranDateTime BETWEEN {date_from} AND {date_to}
  AND L.TranCode IN (64, 65)
  AND P.CardNumber IS NOT NULL
GROUP BY P.CardNumber