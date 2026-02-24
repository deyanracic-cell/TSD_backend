SELECT DISTINCT
      K.CardNumber as Card10,
      K.FirstName as LastName,
      K.SecondName as FirstName,
      K.ThirdName as ThirdName
	FROM [dbo].[Personel] as K
  WHERE FirstName like '%гост%' and FirstName like {num}
  ORDER BY CardNumber