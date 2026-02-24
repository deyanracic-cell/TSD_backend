WITH employees_table AS
  (SELECT DISTINCT
       pl.ID AS EmployeeId,
       pl.FirstName,
       pl.Name AS SecondName,
       pl.MidName AS ThirdName
   FROM dbo.pList pl)
SELECT *
    FROM employees_table
    WHERE FirstName = {first_name}
      AND SecondName= {second_name}
      AND ThirdName={third_name}
UNION
  (SELECT *
       FROM employees_table
       WHERE SecondName = {second_name}
         AND FirstName = {first_name})
UNION
  (SELECT *
       FROM employees_table
       WHERE SecondName = {second_name})
UNION
  (SELECT *
       FROM employees_table
       WHERE SecondName LIKE {second_name_for_selection_by_occurrence})
