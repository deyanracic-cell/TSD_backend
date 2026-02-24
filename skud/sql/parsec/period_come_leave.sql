SET NOCOUNT ON
    declare @cardNumber int
    declare @dtbeg datetime
    declare @dtend datetime
    declare @dtmin datetime
    declare @dtmax datetime


    --set @cardNumber = 126
    --set @dtbeg = '2016-11-15T08:00:00'
    --set @dtend = '2016-11-15T22:00:00'

    set @cardNumber = {card}
    set @dtbeg = {dtbeg}
    set @dtend = {dtend}
    declare @userId int

    SELECT @userId = P.[ID_USER]
      FROM [ParsecDB].[dbo].[Personel] as P
     WHERE P.[CardNumber] = @cardNumber
       AND P.[Deleted] is NULL

    if (@userId is not null)
    begin
		declare @dtbefore datetime
		declare @dtafter datetime
		declare @eventCode nvarchar(15)

		create table #tmpEvents(
			TranCode smallint,
			TranCtrlId int,
			eventCode nvarchar(15)
		)

		:inserts:
		-- insert into #tmpEvents
		-- values(65, 8, 'LEAVE')
		-- insert into #tmpEvents
		-- values(64, 8, 'COME')

        set @eventCode = NULL
        SELECT @dtbefore = TL.[TranDateTime], @eventCode = T.[eventCode]
          FROM [ParsecDB].[dbo].[TransLog] as TL
               LEFT	JOIN #tmpEvents t ON t.[TranCode] = TL.[TranCode] and t.[TranCtrlId] = TL.[TranCtrlId]
         WHERE TL.[TranUserId] = @userId
           AND TL.[TranDateTime] = (SELECT max(TLM.[TranDateTime])
                                      FROM [ParsecDB].[dbo].[TransLog] as TLM
                                           LEFT	JOIN #tmpEvents tm
                                             ON tm.[TranCode] = TLM.[TranCode] and tm.[TranCtrlId] = TLM.[TranCtrlId]
                                     WHERE TLM.[TranUserId] = @userId
                                       AND TLM.[TranDateTime] between dateadd(day, -1, @dtbeg) and @dtbeg
                                       and tm.[eventCode] in ('COME', 'LEAVE'))

        if (@eventCode is NULL or @eventCode != 'COME')
            SELECT @dtmin = MIN(TL.[TranDateTime])
              FROM [ParsecDB].[dbo].[TransLog] as TL
                   LEFT	JOIN #tmpEvents t ON t.[TranCode] = TL.[TranCode] and t.[TranCtrlId] = TL.[TranCtrlId]
             WHERE TL.[TranUserId] = @userId
               AND TL.[TranDateTime] between @dtbeg and @dtend
               and t.[eventCode] = 'COME'
        else
            set @dtmin = @dtbefore

        set @eventCode = NULL
        SELECT @dtafter = TL.[TranDateTime], @eventCode = T.[eventCode]
          FROM [ParsecDB].[dbo].[TransLog] as TL
               LEFT	JOIN #tmpEvents t ON t.[TranCode] = TL.[TranCode] and t.[TranCtrlId] = TL.[TranCtrlId]
         WHERE TL.[TranUserId] = @userId
           AND TL.[TranDateTime] = (SELECT min(TLM.[TranDateTime])
                                      FROM [ParsecDB].[dbo].[TransLog] as TLM
                                           LEFT	JOIN #tmpEvents tm
                                             ON tm.[TranCode] = TLM.[TranCode] and tm.[TranCtrlId] = TLM.[TranCtrlId]
                                     WHERE TLM.[TranUserId] = @userId
                                       AND TLM.[TranDateTime] between @dtend and dateadd(day, 1, @dtend)
                                       and tm.[eventCode] in ('COME', 'LEAVE'))

        if (@eventCode is NULL or @eventCode != 'LEAVE')
            SELECT @dtmax = MAX(TL.[TranDateTime])
              FROM [ParsecDB].[dbo].[TransLog] as TL
                   LEFT	JOIN #tmpEvents t ON t.[TranCode] = TL.[TranCode] and t.[TranCtrlId] = TL.[TranCtrlId]
             WHERE TL.[TranUserId] = @userId
               AND TL.[TranDateTime] between @dtbeg and @dtend
               and t.[eventCode] = 'LEAVE'
        else
            set @dtmax = @dtafter

     	drop table #tmpEvents
    end

    SELECT P.[CardNumber] as CardNumber,
           TLF.[TranCode] as FTranCode,
           TLF.[TranCtrlId] as FTranCtrlId,
           TLF.[TranArea] as FTranArea,
           TLF.[TranDateTime] as FTDT,
           TLL.[TranCode] as LTranCode,
           TLL.[TranCtrlId] as LTranCtrlId,
           TLL.[TranArea] as LTranArea,
           TLL.[TranDateTime] as LTDT
      from [ParsecDB].[dbo].[Personel] as P
           LEFT JOIN [ParsecDB].[dbo].[TransLog] as TLF on TLF.[TranUserId] = P.[ID_USER] and TLF.[TranDateTime] = @dtmin
           LEFT JOIN [ParsecDB].[dbo].[TransLog] as TLL on TLL.[TranUserId] = P.[ID_USER] and TLL.[TranDateTime] = @dtmax
     WHERE P.[ID_USER] = @userId

	SET NOCOUNT OFF