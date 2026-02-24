SELECT DISTINCT
    pl.ID AS Proxy,
    pl.FirstName,
    pl.Name AS SecondName,
    pl.MidName AS ThirdName
FROM [dbo].[pList] pl
WHERE [FirstName] LIKE '%гост%'
ORDER BY FirstName ASC

