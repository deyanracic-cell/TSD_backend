SELECT pl.FirstName AS FirstName,
       pl.Name AS LastName,
       ld.HozOrgan AS LogCard,
       ld.TimeVal AS TimeEntry,
       ld.GUID  AS EventId,
       ld.Mode as EventCode,
       ld.Remark  AS EventName,
       az.Name AS ZoneName,
       az.GIndex AS ZoneCode
FROM [dbo].[pLogData] AS ld
    JOIN [dbo].[pList] AS pl
	ON ld.HozOrgan = pl.ID
    LEFT JOIN [dbo].[AccessZone] az
    ON az.ID = ld.DoorIndex
WHERE ((ld.HozOrgan LIKE {card})
   OR (pl.FirstName LIKE {family}))
  AND ld.Mode in (1, 2)
  AND TimeVal BETWEEN {date_from} AND {date_to}
ORDER BY TimeEntry
