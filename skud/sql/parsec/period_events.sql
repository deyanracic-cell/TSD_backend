select  tl.[TranDateTime] as TDT, tl.[TranCode] as TranCode, tl.[TranCtrlId] as TranCtrl
  from [ParsecDB].[dbo].[TransLog] as tl
 where tl.[Param2] = {card}
   and tl.[TranDateTime] between {dtbeg} and {dtend}
   and tl.[TranCode] in (64, 65)
 order by tl.[TranDateTime] asc