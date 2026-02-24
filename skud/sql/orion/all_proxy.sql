SELECT ld.HozOrgan AS LogCard,
    ld.TimeVal AS TimeEntry,
    ld.GUID  AS EventId,
    ld.Remark AS EventName,
    ld.Mode  AS EventCode,
    az.Name AS ZoneName,
    az.GIndex  AS ZoneCode
FROM [dbo].[pLogData] ld
    LEFT JOIN [dbo].[pList] pl ON ld.[HozOrgan] = pl.ID
    LEFT JOIN [dbo].[AccessZone] az ON az.ID = ld.DoorIndex
WHERE ld.TimeVal BETWEEN {start_date} AND {end_date}
	AND ld.Mode IN (1, 2)
ORDER BY TimeEntry ASC

