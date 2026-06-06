import {createRouter, createWebHistory} from "vue-router";

import Login from '@/pages/Login.vue';
import Index from "@/pages/Index.vue";
import Test from "@/pages/Test.vue";
import CheckUserInfo from "@/components/CheckUserInfo.vue";
import AddUser from "@/components/AddUser.vue";
import Chat from "@/components/Chat.vue";
import PaperLibrary from "@/components/PaperLibrary.vue";
import Register from "@/pages/Register.vue";
import {useUserstore} from "@/store/user";
import {GetCurrentUser} from "@/request/api";

const routes =
    [
        {
            path: '/',
            name: 'Login',
            component: Login
        },
        {
            path: '/register',
            name: 'Register',
            component: Register
        },
        {
            path: '/index',
            name: 'Index',
            component: Index,
            redirect: '/index/chat',
            children: [
                {
                    path: '',
                    redirect: '/index/chat',
                },
                {
                    path: 'users/:username?',
                    name: 'UserCenter',
                    component: CheckUserInfo,
                },
                {
                    path: 'checkUserInfo',
                    redirect: '/index/users',
                },
                {
                    path: 'checkUserInfo/:username',
                    redirect: (to: any) => `/index/users/${to.params.username}`,
                },
                {
                    path: 'addUser',
                    component: AddUser,
                },
                {
                    path: 'chat',
                    component: Chat,
                },
                {
                    path: 'library',
                    component: PaperLibrary,
                },
            ]

        },
        {
            path: '/test',
            name: 'Test',
            component: Test
        }
    ];

const router = createRouter({
    history: createWebHistory(),
    routes
});

router.beforeEach(async (to) => {
    const userStore = useUserstore()
    if (!to.path.startsWith('/index')) {
        return true
    }
    if (!userStore.token) {
        return '/'
    }
    try {
        const user = await GetCurrentUser()
        if (user.username && user.username !== userStore.userName) {
            userStore.setAuth(user.username, userStore.token)
        }
        userStore.setUserFlags(user.is_superuser, user.is_active)
        if ((to.path.startsWith('/index/users') || to.path.startsWith('/index/addUser')) && !user.is_superuser) {
            return '/index/chat'
        }
        return true
    } catch (error) {
        userStore.clearAuth()
        return '/'
    }
});

export default router;
