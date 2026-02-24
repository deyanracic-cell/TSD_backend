SELECT
  [FirstName] as FirstName,
  [SecondName] as LastName,
  P.CardNumber as LogCard,
  L.TranDateTime as TimeEntry,
  L.TranCode as EventCode,
  L.TranDesc as EventName,
  L.TranCtrlId as ZoneCode,
  L.TranArea as ZoneName
FROM [ParsecDB].[dbo].[TransLog] as L
LEFT JOIN [ParsecDB].[dbo].[Personel] as P ON P.[ID_USER] = L.[TranUserId]
WHERE ((P.CardNumber LIKE ({card})) OR ([FirstName] LIKE {family}))
  AND L.TranDateTime BETWEEN convert(datetime2, {date_from}) AND convert(datetime2, {date_to})
  AND L.TranCode IN (64, 65)
ORDER BY TimeEntry ASC