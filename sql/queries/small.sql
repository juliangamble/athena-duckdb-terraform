-- A small lookup: 1 million suppliers, grouped by region.
select r_name, count(*) as suppliers
from supplier
join nation on s_nationkey = n_nationkey
join region on n_regionkey = r_regionkey
group by r_name
order by r_name
