SELECT
  TL.NUM_KD as cardNo,
  MAX(TL.DTNOW) as TDT,
  P.N as UserId,
  TL.EV_N as TranCode,
  TL.POBJ_TEXT as TranArea,
  TL.POBJ_N as TranCtrl
FROM [dbo].[LOGTAB] as TL
LEFT JOIN [dbo].[CLITAB] as P
  ON TL.CLI_N = P.N
WHERE TL.NUM_KD IN ({cards}) AND EV_N IN (7,8,9,10)
GROUP BY TL.NUM_KD,  P.N, TL.EV_N, TL.POBJ_TEXT, TL.POBJ_N