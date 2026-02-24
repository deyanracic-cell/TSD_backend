SELECT DISTINCT
      L.NUM_KD as Card16,
      L.S_NAME as FirstName,
      L.F_NAME as LastName,
      L.M_NAME as ThirdName
  FROM [dbo].[CLITAB] as L
  WHERE ((F_NAME LIKE {Last_name}) OR (NUM_KD LIKE {card}))
  ORDER BY FirstName