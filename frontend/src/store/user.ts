import {defineStore} from "pinia";

const USERNAME_KEY = 'paper_assistant_username'
const TOKEN_KEY = 'paper_assistant_token'
const SUPERUSER_KEY = 'paper_assistant_is_superuser'
const ACTIVE_KEY = 'paper_assistant_is_active'

export const useUserstore = defineStore(
    'user',
    {
        state() {
            return {
                userName: localStorage.getItem(USERNAME_KEY) || '',
                token: localStorage.getItem(TOKEN_KEY) || '',
                isSuperuser: localStorage.getItem(SUPERUSER_KEY) === 'true',
                isActive: localStorage.getItem(ACTIVE_KEY) !== 'false',
            }
        },
        actions: {
            setAuth(userName: string, token: string) {
                this.userName = userName
                this.token = token
                localStorage.setItem(USERNAME_KEY, userName)
                localStorage.setItem(TOKEN_KEY, token)
            },
            setUserFlags(isSuperuser: boolean | number | string, isActive: boolean | number | string = true) {
                const nextSuperuser = isSuperuser === true || isSuperuser === 1 || isSuperuser === '1' || isSuperuser === 'true'
                const nextActive = !(isActive === false || isActive === 0 || isActive === '0' || isActive === 'false')
                this.isSuperuser = nextSuperuser
                this.isActive = nextActive
                localStorage.setItem(SUPERUSER_KEY, String(nextSuperuser))
                localStorage.setItem(ACTIVE_KEY, String(nextActive))
            },
            clearAuth() {
                this.userName = ''
                this.token = ''
                this.isSuperuser = false
                this.isActive = true
                localStorage.removeItem(USERNAME_KEY)
                localStorage.removeItem(TOKEN_KEY)
                localStorage.removeItem(SUPERUSER_KEY)
                localStorage.removeItem(ACTIVE_KEY)
            },
        },
    }
)
