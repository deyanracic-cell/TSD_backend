SELECT
  P.CardNumber as cardNo,
  MAX(TL.TranDateTime) as TDT,
	TL.TranCtrlId as TranCtrl,
  TL.TranCode as TranCode,
  TL.TranUserId as UserId,
  TL.TranArea as TranArea
FROM [ParsecDB].[dbo].[TransLog] as TL
LEFT JOIN [ParsecDB].[dbo].[Personel] as P ON P.ID_USER = TL.TranUserId
WHERE P.CardNumber IN ({cards}) AND TL.TranCode IN (64,65)
GROUP BY P.CardNumber, TL.TranCtrlId, TL.TranCode, TL.TranUserId, TL.TranArea