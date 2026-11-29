package com.sightline.terminal

import android.app.Application
import com.sightline.terminal.di.AppContainer

class SightlineApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}
