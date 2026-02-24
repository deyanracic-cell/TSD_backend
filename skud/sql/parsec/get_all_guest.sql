SELECT DISTINCT
      K.CardNumber as Proxy,
      K.FirstName as FirstName,
      K.SecondName as SecondName,
      K.ThirdName as ThirdName
	FROM [dbo].[Personel] as K
  WHERE FirstName like '%гостевой%'
        or FirstName like '%гость%'
        or FirstName like '%гостевая%'
        or SecondName like '%гостевой%'
        or SecondName like '%гость%'
        or SecondName like '%гостевая%'
  ORDER BY CardNumber