import { create } from 'zustand'
import type { CityInfo } from '../api/types'

interface CityStore {
  cities: CityInfo[]
  selectedSlug: string | null
  setCities: (cities: CityInfo[]) => void
  selectCity: (slug: string) => void
}

export const useCityStore = create<CityStore>((set) => ({
  cities: [],
  selectedSlug: null,
  setCities: (cities) => set({ cities }),
  selectCity: (slug) => set({ selectedSlug: slug }),
}))
