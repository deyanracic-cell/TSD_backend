SELECT ld.GUID  AS EventId,
	ld.HozOrgan AS LogCard,
	ld.TimeVal AS TimeEntry,
	ld.Mode  AS EventCode,
	ld.Remark  AS EventName,
	az.Name AS ZoneName,
	az.GIndex  AS ZoneCode
FROM [dbo].[pLogData] ld
    LEFT JOIN [dbo].[AccessZone] az
        ON az.GIndex = ld.DoorIndex
WHERE ld.[TimeVal] BETWEEN {start_date} AND {end_date}
  AND ld.Event = 32
  AND ld.Mode in (1 ,2)
  AND ld.HozOrgan IN ({cards})
