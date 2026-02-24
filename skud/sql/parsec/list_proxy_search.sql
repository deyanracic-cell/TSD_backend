SELECT DISTINCT
      K.CardNumber as Card10,
      K.FirstName as LastName,
      K.SecondName as FirstName,
      K.ThirdName as ThirdName
	FROM [dbo].[Personel] as K
  WHERE ((FirstName LIKE {Last_name}) OR (CardNumber LIKE {card}))
  ORDER BY FirstName