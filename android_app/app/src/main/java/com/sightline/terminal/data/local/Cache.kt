package com.sightline.terminal.data.local

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase

/** One row per endpoint+query: the last good JSON body and when it was fetched. */
@Entity(tableName = "cached_response")
data class CachedResponse(
    @PrimaryKey val key: String,
    val json: String,
    val fetchedAt: Long,
)

@Dao
interface CacheDao {
    @Query("SELECT * FROM cached_response WHERE `key` = :key LIMIT 1")
    suspend fun get(key: String): CachedResponse?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(row: CachedResponse)

    @Query("DELETE FROM cached_response WHERE fetchedAt < :before")
    suspend fun prune(before: Long)
}

@Database(entities = [CachedResponse::class], version = 1, exportSchema = true)
abstract class IntelDatabase : RoomDatabase() {
    abstract fun cache(): CacheDao

    companion object {
        fun build(ctx: Context): IntelDatabase =
            Room.databaseBuilder(ctx, IntelDatabase::class.java, "sightline-intel.db").fallbackToDestructiveMigration().build()
    }
}
