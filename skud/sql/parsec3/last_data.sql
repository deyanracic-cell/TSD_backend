SELECT I.[CODE] as cardNo,
		   I.[PERS_ID] as UserId,
		   TL.[TRANTYPE_ID] as TranCode,
		   TL.[COMP_ID] as TranCtrl,
           DATEADD(HOUR, 10, TL.[TRAN_DATE]) as TDT
      FROM [Parsec3].[dbo].[IDENTIFIER] as I
           LEFT JOIN [Parsec3Trans].[dbo].[TRANSLOG] as TL
             ON TL.[USR_ID] = I.[PERS_ID] AND TL.[TRAN_DATE] = (SELECT MAX(TL2.[TRAN_DATE])
                                                                         FROM [Parsec3Trans].[dbo].[TRANSLOG] as TL2
                                                                        WHERE TL2.[USR_ID] = I.[PERS_ID]
                                                                          AND TL2.[TRANTYPE_ID] in (590152, 590153, 590144, 590145) )
                AND TL.[TRANTYPE_ID] in (590152, 590153, 590144, 590145)
     WHERE I.[CODE] IN ({cards})