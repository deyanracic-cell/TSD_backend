SELECT tl.HozOrgan as cardNo,
       MAX(tl.TimeVal) AS TDT,
       tl.HozOrgan AS UserId,
       tl.Mode AS TranCode,
       az.Name AS TranArea,
       az.GIndex  AS TranCtrl
FROM [dbo].[pLogData] AS tl
    LEFT JOIN [dbo].[AccessZone] az
    ON az.ID = tl.DoorIndex
WHERE tl.HozOrgan IN ({cards})
    AND tl.Mode IN (1, 2)
GROUP BY tl.HozOrgan, tl.Mode , az.Name, az.GIndex
