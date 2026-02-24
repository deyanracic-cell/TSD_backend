SELECT DISTINCT
 [FirstName],
 [SecondName],
 [ThirdName],
 [CardNumber] as Card10,
  CAST ([CardNumber] as VARBINARY(3)) as Card16
  FROM [dbo].[Personel]
WHERE [dbo].[Personel].[Deleted] is NULL
   and [dbo].[Personel].[CardNumber] > 0
ORDER BY FirstName ASC
