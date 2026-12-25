-- The 8 TPC-H tables, for reading. scripts/load.py builds the same statements from
-- tables.json, so change that file, not this one.
--
-- Each table is loaded in two steps, both on Athena engine version 3:
--   1. define NAME_text over AWS's public text files
--   2. copy it into a Parquet table called NAME, which both engines query:
--
--      create table NAME with (format = 'PARQUET', write_compression = 'ZSTD',
--        external_location = 's3://YOUR-BUCKET/parquet/NAME/')
--      as select * from NAME_text;

-- 5 rows
create external table if not exists region_text (
  r_regionkey bigint,
  r_name      string,
  r_comment   string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/region/';

-- 25 rows
create external table if not exists nation_text (
  n_nationkey bigint,
  n_name      string,
  n_regionkey bigint,
  n_comment   string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/nation/';

-- 1,000,000 rows
create external table if not exists supplier_text (
  s_suppkey   bigint,
  s_name      string,
  s_address   string,
  s_nationkey bigint,
  s_phone     string,
  s_acctbal   decimal(12,2),
  s_comment   string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/supplier/';

-- 15,000,000 rows
create external table if not exists customer_text (
  c_custkey    bigint,
  c_name       string,
  c_address    string,
  c_nationkey  bigint,
  c_phone      string,
  c_acctbal    decimal(12,2),
  c_mktsegment string,
  c_comment    string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/customer/';

-- 20,000,000 rows
create external table if not exists part_text (
  p_partkey     bigint,
  p_name        string,
  p_mfgr        string,
  p_brand       string,
  p_type        string,
  p_size        int,
  p_container   string,
  p_retailprice decimal(12,2),
  p_comment     string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/part/';

-- 80,000,000 rows
create external table if not exists partsupp_text (
  ps_partkey    bigint,
  ps_suppkey    bigint,
  ps_availqty   int,
  ps_supplycost decimal(12,2),
  ps_comment    string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/partsupp/';

-- 150,000,000 rows
create external table if not exists orders_text (
  o_orderkey      bigint,
  o_custkey       bigint,
  o_orderstatus   string,
  o_totalprice    decimal(12,2),
  o_orderdate     date,
  o_orderpriority string,
  o_clerk         string,
  o_shippriority  int,
  o_comment       string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/orders/';

-- 600,037,902 rows
create external table if not exists lineitem_text (
  l_orderkey      bigint,
  l_partkey       bigint,
  l_suppkey       bigint,
  l_linenumber    int,
  l_quantity      decimal(12,2),
  l_extendedprice decimal(12,2),
  l_discount      decimal(12,2),
  l_tax           decimal(12,2),
  l_returnflag    string,
  l_linestatus    string,
  l_shipdate      date,
  l_commitdate    date,
  l_receiptdate   date,
  l_shipinstruct  string,
  l_shipmode      string,
  l_comment       string
)
row format delimited fields terminated by '|'
location 's3://redshift-downloads/TPC-H/2.18/100GB/lineitem/';
