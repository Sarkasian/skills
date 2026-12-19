# orders

The id was written into the SQL text with an f-string, so a value such as 1 OR 1=1 matched every row and abc raised an error. The id is now a bound parameter.
