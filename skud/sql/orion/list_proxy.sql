SELECT DISTINCT
    pl.ID AS Card16,
    pl.FirstName AS FirstName,
    pl.Name AS SecondName,
    pl.MidName AS ThirdName
FROM [dbo].[pList] pl
ORDER BY FirstName ASC
