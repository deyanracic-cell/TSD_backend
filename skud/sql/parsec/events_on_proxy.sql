SELECT
  P.CardNumber as LogCard,
  L.TranDateTime as TimeEntry,
  L.TranCode as EventCode,
  L.TranDesc as EventName,
  L.TranCtrlId as ZoneCode,
  L.TranArea as ZoneName
FROM [ParsecDB].[dbo].[TransLog] as L
LEFT JOIN [ParsecDB].[dbo].[Personel] as P ON P.[ID_USER] = L.[TranUserId]
WHERE P.CardNumber IN ({cards})
  AND L.TranDateTime BETWEEN {start_date} AND {end_date}
  AND L.TranCode IN (64, 65)
ORDER BY TimeEntry ASC