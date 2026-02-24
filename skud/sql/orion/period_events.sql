SELECT tl.TimeVal AS TDT,
       tl.Mode AS TranCode,
       az.GIndex AS TranCtrl
FROM [dbo].[pLogData] AS tl
    LEFT JOIN [dbo].[AccessZone] az
    ON az.ID = tl.DoorIndex
WHERE tl.HozOrgan IN ({card})
    AND tl.TimeVal BETWEEN {dtbeg} AND {dtend}
    AND tl.Mode IN (1, 2)
ORDER BY TimeVal asc


