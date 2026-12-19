import hashlib
import hmac

from pyspark.sql import functions as F

from conftest import KEY
from teletrust import masking


def test_native_hmac_matches_python(spark):
    row = spark.sql("select 'customer|SRC-1' as v").select(masking.hmac_sha256(F.col("v"), KEY).alias("h")).first()
    assert row.h == hmac.new(KEY, b"customer|SRC-1", hashlib.sha256).hexdigest()


def test_same_key_same_id_and_null_stays_null(spark):
    df = spark.sql("select * from values ('a'), ('a'), ('b'), (cast(null as string)) t(v)")
    ids = [r[0] for r in df.select(masking.test_id("TC-", "customer", F.col("v"), KEY)).collect()]
    assert ids[0] == ids[1] != ids[2]
    assert ids[3] is None
